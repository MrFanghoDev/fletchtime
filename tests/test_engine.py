import unittest

from fletchtime.engine import (
    FlintConfig,
    FlintMode,
    IndoorConfig,
    IndoorMode,
    MatchEngine,
    Phase,
)


def simple_indoor_engine() -> MatchEngine:
    cfg = IndoorConfig(
        series=1,
        ends_per_series=2,
        prep_time=10,
        shoot_time=120,
        orange_warning_time=30,
        turn_mode="ab_only",
    )
    return MatchEngine(IndoorMode(cfg))


class TestMatchEngineTicking(unittest.TestCase):
    def test_initial_state_is_first_step(self) -> None:
        engine = simple_indoor_engine()
        state = engine.current_state
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.time_left, 10)
        self.assertEqual(state.end_number, 1)
        self.assertEqual(state.current_turn, "A-B")

    def test_tick_counts_down_within_a_step(self) -> None:
        engine = simple_indoor_engine()
        state = engine.tick(3)
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.time_left, 7)

    def test_tick_crosses_into_next_step_exactly(self) -> None:
        engine = simple_indoor_engine()
        state = engine.tick(10)  # exactly the RED duration
        self.assertEqual(state.phase, Phase.GREEN)
        self.assertEqual(state.time_left, 120)

    def test_tick_cascades_through_multiple_steps_after_lag(self) -> None:
        """A single large dt (e.g. after the process was suspended) should
        still land on the correct step -- but never skip past a PAUSE step:
        the end of a volée always requires a manual next(), no matter how
        large the elapsed time was."""
        engine = simple_indoor_engine()
        # RED(10) + GREEN(120, continuous) = 130s for end 1, then PAUSE
        # (indefinite) before end 2 -- a huge dt must stop there, not
        # auto-start end 2.
        state = engine.tick(135)
        self.assertEqual(state.phase, Phase.PAUSE)
        self.assertEqual(state.end_number, 2)  # preview of the upcoming end
        self.assertEqual(state.time_left, 0.0)

        # only a manual next() actually starts end 2
        state = engine.next()
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.end_number, 2)
        self.assertEqual(state.time_left, 10)

    def test_reaching_the_end_of_sequence_finishes(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=1,
            prep_time=1,
            shoot_time=1,
            orange_warning_time=1,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg))
        state = engine.tick(3)  # exactly consumes the only end
        self.assertTrue(state.finished)
        self.assertEqual(state.phase, Phase.FINISHED)

        # further ticks must not raise or move past "finished"
        state = engine.tick(100)
        self.assertTrue(state.finished)


class TestMatchEngineManualControl(unittest.TestCase):
    def test_next_advances_to_next_step_regardless_of_time_left(self) -> None:
        engine = simple_indoor_engine()
        state = engine.next()
        self.assertEqual(state.phase, Phase.GREEN)
        self.assertEqual(state.time_left, 120)

    def test_next_through_full_end_reaches_pause_previewing_next_end(self) -> None:
        engine = simple_indoor_engine()
        for _ in range(2):  # RED -> GREEN -> PAUSE (preview end 2)
            state = engine.next()
        self.assertEqual(state.phase, Phase.PAUSE)
        self.assertEqual(state.end_number, 2)

        state = engine.next()  # timing officer starts end 2
        self.assertEqual(state.end_number, 2)
        self.assertEqual(state.phase, Phase.RED)

    def test_ab_then_cd_relay_within_the_same_end_via_next(self) -> None:
        """A-B et C-D tirent la même volée : le numéro ne doit pas changer
        entre les deux relais, seul le tireur actif change."""
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=90,
            orange_warning_time=30,
            turn_mode="ab_then_cd",
        )
        engine = MatchEngine(IndoorMode(cfg))

        state = engine.current_state
        self.assertEqual(state.current_turn, "A-B")
        self.assertEqual(state.end_number, 1)

        for _ in range(2):  # RED -> GREEN of A-B's relay
            state = engine.next()
        self.assertEqual(state.phase, Phase.RED)  # C-D's own prep, same end
        self.assertEqual(state.current_turn, "C-D")
        self.assertEqual(state.end_number, 1)  # unchanged -- still volée 1

        for _ in range(2):  # RED -> GREEN of C-D's relay
            state = engine.next()
        self.assertEqual(state.phase, Phase.PAUSE)  # now end 1 is truly over
        self.assertEqual(state.end_number, 2)  # preview of end 2
        self.assertEqual(state.current_turn, "A-B")  # end 2 restarts with A-B


class TestMatchEngineEmergency(unittest.TestCase):
    def test_emergency_freezes_the_clock(self) -> None:
        engine = simple_indoor_engine()
        engine.tick(4)  # time_left now 6
        state = engine.emergency()
        self.assertEqual(state.phase, Phase.EMERGENCY)
        self.assertEqual(state.time_left, 6)

        # ticking further must not change anything while frozen
        state = engine.tick(50)
        self.assertEqual(state.phase, Phase.EMERGENCY)
        self.assertEqual(state.time_left, 6)

    def test_next_is_ignored_during_emergency(self) -> None:
        engine = simple_indoor_engine()
        engine.emergency()
        state = engine.next()
        self.assertEqual(state.phase, Phase.EMERGENCY)

    def test_resume_restores_saved_time_by_default(self) -> None:
        engine = simple_indoor_engine()
        engine.tick(4)
        engine.emergency()
        state = engine.resume()
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.time_left, 6)

    def test_resume_can_adjust_time_left(self) -> None:
        """FFTL rule: compensate archers for time lost to equipment failure."""
        engine = simple_indoor_engine()
        engine.tick(4)
        engine.emergency()
        state = engine.resume(adjusted_time_left=10)
        self.assertEqual(state.time_left, 10)


class TestMatchEnginePause(unittest.TestCase):
    def test_pause_stops_ticking_and_play_resumes_it(self) -> None:
        engine = simple_indoor_engine()
        engine.pause()
        state = engine.tick(5)
        self.assertEqual(state.time_left, 10)  # unchanged

        engine.play()
        state = engine.tick(5)
        self.assertEqual(state.time_left, 5)


class TestMatchEngineSoundEvents(unittest.TestCase):
    def test_first_step_event_is_pending_immediately(self) -> None:
        engine = simple_indoor_engine()
        self.assertEqual(engine.pop_pending_events(), ["prep_start"])

    def test_events_are_consumed_once(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()  # drain initial event
        self.assertEqual(engine.pop_pending_events(), [])

    def test_tick_transition_emits_new_step_event(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()
        engine.tick(10)  # crosses RED -> GREEN
        self.assertEqual(engine.pop_pending_events(), ["shoot_start"])

    def test_cascading_tick_emits_all_crossed_events_in_order(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()
        # RED(10)->GREEN(120)->PAUSE: the overshoot lands past the orange
        # window straight into the indefinite PAUSE, so no "warning_orange"
        # fires here -- see test_orange_threshold_* below for the normal,
        # non-overshooting case. Landing on PAUSE does fire "end_of_volee".
        engine.tick(135)
        self.assertEqual(engine.pop_pending_events(), ["shoot_start", "end_of_volee"])

    def test_orange_threshold_switches_phase_without_resetting_the_countdown(self) -> None:
        """Le point central du correctif : un seul décompte continu de
        120s, qui passe juste à l'orange dans les 30 dernières secondes --
        pas de redémarrage ni de saut de valeur affichée."""
        engine = simple_indoor_engine()
        engine.tick(10)  # enter GREEN(120)
        state = engine.tick(85)  # 120 - 85 = 35s left, still green
        self.assertEqual(state.phase, Phase.GREEN)
        self.assertEqual(state.time_left, 35)

        state = engine.tick(6)  # 35 - 6 = 29s left, crosses the 30s threshold
        self.assertEqual(state.phase, Phase.ORANGE)
        self.assertEqual(state.time_left, 29)  # continuous, no jump/reset
        self.assertEqual(state.end_number, 1)  # same volée throughout

    def test_orange_threshold_sound_event_fires_once(self) -> None:
        engine = simple_indoor_engine()
        engine.tick(10)  # enter GREEN
        engine.pop_pending_events()

        engine.tick(91)  # 120 - 91 = 29s left, crosses the 30s threshold
        self.assertEqual(engine.pop_pending_events(), ["warning_orange"])

        engine.tick(5)  # still under threshold, must not re-fire
        self.assertEqual(engine.pop_pending_events(), [])

    def test_countdown_tick_seconds_is_configurable(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=120,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg), countdown_tick_seconds=3)
        engine.tick(10)  # enter GREEN(120)
        engine.pop_pending_events()

        engine.tick(117)  # 120 - 117 = 3s left, crosses the (now 3s) threshold
        events = engine.pop_pending_events()
        self.assertEqual(events.count("countdown_tick"), 1)

        events = []
        for _ in range(3):  # 3,2,1,0 : encore 3 ticks, pas 5 (valeur par défaut)
            engine.tick(1)
            events.extend(engine.pop_pending_events())
        self.assertEqual(events.count("countdown_tick"), 2)  # 2s et 1s -- pas de tick à 0

    def test_countdown_tick_seconds_zero_disables_it_entirely(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=120,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg), countdown_tick_seconds=0)
        engine.tick(10)
        engine.pop_pending_events()
        engine.tick(120)  # va jusqu'à la fin de la volée
        events = engine.pop_pending_events()
        self.assertNotIn("countdown_tick", events)

    def test_negative_countdown_tick_seconds_raises(self) -> None:
        cfg = IndoorConfig(series=1, ends_per_series=1)
        with self.assertRaises(ValueError):
            MatchEngine(IndoorMode(cfg), countdown_tick_seconds=-1)

    def test_pause_and_play_fire_distinct_sounds(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()

        engine.pause()
        self.assertEqual(engine.pop_pending_events(), ["pause_start"])

        engine.play()
        self.assertEqual(engine.pop_pending_events(), ["pause_end"])

    def test_pause_sound_only_fires_once_even_if_called_again(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()
        engine.pause()
        engine.pop_pending_events()

        engine.pause()  # déjà en pause, no-op
        self.assertEqual(engine.pop_pending_events(), [])

    def test_emergency_and_resume_fire_distinct_sounds(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()

        engine.emergency()
        self.assertEqual(engine.pop_pending_events(), ["emergency_start"])

        engine.resume()
        self.assertEqual(engine.pop_pending_events(), ["emergency_end"])

    def test_emergency_sound_only_fires_once_even_if_called_again(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()
        engine.emergency()
        engine.pop_pending_events()

        engine.emergency()  # already in emergency, no-op
        self.assertEqual(engine.pop_pending_events(), [])

    def test_stop_fires_end_of_match(self) -> None:
        engine = simple_indoor_engine()
        engine.pop_pending_events()
        engine.stop()
        self.assertEqual(engine.pop_pending_events(), ["end_of_match"])

    def test_reaching_the_natural_end_fires_end_of_match(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=1,
            prep_time=1,
            shoot_time=1,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg))
        engine.pop_pending_events()
        state = engine.tick(3)  # exactly consumes the only end
        self.assertTrue(state.finished)
        self.assertIn("end_of_match", engine.pop_pending_events())

    def test_landing_on_pause_fires_end_of_volee(self) -> None:
        engine = simple_indoor_engine()
        engine.next()  # RED -> GREEN
        engine.pop_pending_events()
        state = engine.next()  # GREEN -> PAUSE
        self.assertEqual(state.phase, Phase.PAUSE)
        self.assertEqual(engine.pop_pending_events(), ["end_of_volee"])

    def test_countdown_ticks_fire_once_per_second_for_the_last_five(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=120,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg))
        engine.tick(10)  # enter GREEN(120)
        engine.pop_pending_events()

        engine.tick(114)  # 120 - 114 = 6s left, not yet in the last 5
        self.assertEqual(engine.pop_pending_events(), [])

        events = []
        for _ in range(6):  # 6s -> 5,4,3,2,1,0 : one tick per second
            state = engine.tick(1)
            events.extend(engine.pop_pending_events())
        self.assertEqual(events.count("countdown_tick"), 5)
        self.assertEqual(state.time_left, 0)

    def test_countdown_tick_does_not_refire_within_the_same_second(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=120,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg))
        engine.pop_pending_events()  # drain initial prep_start
        engine.tick(10)  # enter GREEN
        engine.pop_pending_events()  # drain shoot_start

        engine.tick(115.4)  # 120 - 115.4 = 4.6s left, crosses the "5" tick
        self.assertEqual(engine.pop_pending_events(), ["countdown_tick"])

        engine.tick(0.3)  # 4.6 - 0.3 = 4.3s -- still within the "4" bucket,
        # no new integer boundary crossed yet
        self.assertEqual(engine.pop_pending_events(), [])

    def test_countdown_ticks_reset_on_restart(self) -> None:
        cfg = IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=120,
            orange_warning_time=0,
            turn_mode="ab_only",
        )
        engine = MatchEngine(IndoorMode(cfg))
        engine.tick(10)
        engine.tick(116)  # well into the last 5 seconds, several ticks fired
        engine.pop_pending_events()

        engine.restart()
        engine.pop_pending_events()  # drain the initial prep_start
        engine.next()  # RED -> GREEN
        engine.pop_pending_events()
        engine.tick(116)  # should be able to fire the same ticks again
        self.assertIn("countdown_tick", engine.pop_pending_events())


class TestMatchEngineWithFlintMode(unittest.TestCase):
    def test_walkup_arrow_switches_to_orange_with_10s_left(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))
        for _ in range(6 * 3):  # skip to the walk-up end's first arrow
            engine.next()
        engine.next()  # leave the arrow's RED prep, enter GREEN(45, orange@10)

        state = engine.tick(34)  # 45 - 34 = 11s left, still green
        self.assertEqual(state.phase, Phase.GREEN)
        self.assertEqual(state.time_left, 11)

        state = engine.tick(1)  # 11 - 1 = 10s left, crosses the threshold
        self.assertEqual(state.phase, Phase.ORANGE)
        self.assertEqual(state.time_left, 10)
        self.assertEqual(state.arrow_in_end, 1)  # same arrow throughout

    def test_engine_plays_through_a_full_flint_unit(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))

        # each standard end is RED+GREEN(continu)+PAUSE (3 steps); play
        # through all 6 via next(), landing on the walk-up end's first arrow
        for _ in range(6 * 3):
            engine.next()

        state = engine.current_state
        self.assertEqual(state.end_number, 7)  # walk-up end
        self.assertEqual(state.arrow_in_end, 1)
        self.assertEqual(state.phase, Phase.RED)

    def test_walkup_arrows_play_back_to_back_without_looping(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))
        for _ in range(6 * 3):  # skip to the walk-up end (see test above)
            engine.next()

        seen_arrows = []
        for _ in range(8):  # 4 arrows x (RED, GREEN)
            state = engine.current_state
            if state.phase == Phase.GREEN:
                seen_arrows.append(state.arrow_in_end)
            engine.next()

        self.assertEqual(seen_arrows, [1, 2, 3, 4])
        self.assertTrue(engine.current_state.finished)


class TestMatchEngineStopRestartGoto(unittest.TestCase):
    def test_stop_ends_the_match_immediately(self) -> None:
        engine = simple_indoor_engine()
        engine.tick(3)
        state = engine.stop()
        self.assertTrue(state.finished)
        self.assertEqual(state.phase, Phase.FINISHED)

        # further ticks/next must not resurrect the match
        self.assertTrue(engine.tick(5).finished)
        self.assertTrue(engine.next().finished)

    def test_restart_goes_back_to_the_very_first_step(self) -> None:
        engine = simple_indoor_engine()
        for _ in range(5):  # move well into the match
            engine.next()
        state = engine.restart()

        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.end_number, 1)
        self.assertEqual(state.current_turn, "A-B")
        self.assertEqual(state.time_left, 10)

    def test_restart_re_emits_the_first_step_event(self) -> None:
        engine = simple_indoor_engine()
        engine.next()
        engine.pop_pending_events()
        engine.restart()
        self.assertEqual(engine.pop_pending_events(), ["prep_start"])

    def test_restart_clears_emergency_and_finished_state(self) -> None:
        engine = simple_indoor_engine()
        engine.stop()
        state = engine.restart()
        self.assertFalse(state.finished)
        self.assertEqual(state.phase, Phase.RED)

    def test_goto_lands_on_the_pause_preview_before_the_target_end(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))
        state = engine.goto(unit_number=1, end_number=3)

        self.assertEqual(state.phase, Phase.PAUSE)
        self.assertEqual(state.end_number, 3)
        self.assertEqual(state.distance_label, "30 yards")

        # timing officer presses next() when ready -- that's what actually starts it
        state = engine.next()
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.end_number, 3)

    def test_goto_the_very_first_end_has_no_preview_pause_to_land_on(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))
        state = engine.goto(unit_number=1, end_number=1)
        self.assertEqual(state.phase, Phase.RED)  # nothing precedes end 1

    def test_goto_can_target_a_specific_walkup_arrow(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        engine = MatchEngine(FlintMode(cfg))
        # arrow 1 has a preview pause (announcing the whole walk-up end)
        state = engine.goto(unit_number=1, end_number=7, arrow_in_end=1)
        self.assertEqual(state.phase, Phase.PAUSE)
        self.assertEqual(state.arrow_in_end, 1)

        # arrows 2-4 don't (continuous walk-up, no retrieval in between)
        state = engine.goto(unit_number=1, end_number=7, arrow_in_end=3)
        self.assertEqual(state.phase, Phase.RED)
        self.assertEqual(state.arrow_in_end, 3)
        self.assertEqual(state.distance_label, "20 yards")

    def test_goto_unknown_target_raises(self) -> None:
        engine = simple_indoor_engine()
        with self.assertRaises(ValueError):
            engine.goto(unit_number=1, end_number=99)

    def test_goto_clears_finished_and_emergency_state(self) -> None:
        engine = simple_indoor_engine()
        engine.stop()
        state = engine.goto(unit_number=1, end_number=1)
        self.assertFalse(state.finished)
        self.assertEqual(state.phase, Phase.RED)


class TestMatchEngineGotoBounds(unittest.TestCase):
    """goto_bounds() décrit ce que goto() peut réellement atteindre -- sert
    à dire à l'opérateur ce qui existe quand il demande une cible absente."""

    def test_indoor_deux_series_deux_relais_sans_walkup(self) -> None:
        cfg = IndoorConfig(series=2, ends_per_series=6, turn_mode="ab_then_cd")
        bounds = MatchEngine(IndoorMode(cfg)).goto_bounds()
        self.assertEqual(bounds["units"], [1, 2])
        self.assertEqual(bounds["max_end"], 6)
        self.assertEqual(bounds["turns"], ["A-B", "C-D"])
        self.assertIsNone(bounds["walkup_end"])
        self.assertEqual(bounds["max_arrow"], 0)

    def test_flint_decrit_le_walkup(self) -> None:
        cfg = FlintConfig(units=2, standard_ends_per_unit=6, turn_mode="ab_then_cd")
        bounds = MatchEngine(FlintMode(cfg)).goto_bounds()
        self.assertEqual(bounds["units"], [1, 2])
        self.assertEqual(bounds["max_end"], 7)  # 6 volées standards + le walk-up
        self.assertEqual(bounds["walkup_end"], 7)
        self.assertEqual(bounds["max_arrow"], cfg.walkup_arrows)

    def test_un_seul_relais_masque_l_autre(self) -> None:
        cfg = FlintConfig(units=1, turn_mode="ab_only")
        self.assertEqual(MatchEngine(FlintMode(cfg)).goto_bounds()["turns"], ["A-B"])

    def test_chaque_cible_annoncee_est_atteignable_et_pas_la_suivante(self) -> None:
        # Cohérence avec goto() lui-même : tout ce que les bornes annoncent
        # existe, et un cran au-delà est refusé -- sinon le message d'aide
        # affiché à l'opérateur mentirait.
        cfg = FlintConfig(units=2, turn_mode="ab_then_cd")
        engine = MatchEngine(FlintMode(cfg))
        bounds = engine.goto_bounds()
        for unit in bounds["units"]:
            for end in range(1, bounds["max_end"] + 1):
                for turn in bounds["turns"]:
                    engine.goto(unit_number=unit, end_number=end, turn=turn)
        with self.assertRaises(ValueError):
            engine.goto(unit_number=bounds["units"][-1] + 1, end_number=1)
        with self.assertRaises(ValueError):
            engine.goto(unit_number=1, end_number=bounds["max_end"] + 1)

    def test_la_copie_renvoyee_ne_modifie_pas_l_original(self) -> None:
        engine = simple_indoor_engine()
        engine.goto_bounds()["units"].append(99)
        self.assertEqual(engine.goto_bounds()["units"], [1])


class TestMatchEngineSnapshotRestore(unittest.TestCase):
    """Couvre la récupération après un plantage/redémarrage du serveur --
    voir fletchtime.server.match_server, qui persiste ce snapshot sur
    disque et le recharge au démarrage."""

    def _cfg(self) -> IndoorConfig:
        return IndoorConfig(
            series=1,
            ends_per_series=2,
            prep_time=10,
            shoot_time=240,
            orange_warning_time=30,
            turn_mode="ab_only",
        )

    def test_restore_reproduces_the_exact_same_state_mid_match(self) -> None:
        engine1 = MatchEngine(IndoorMode(self._cfg()))
        engine1.tick(10)  # RED -> GREEN
        engine1.tick(215)  # avance -> franchit le seuil orange (30s)
        engine1.pop_pending_events()
        state_before = engine1.current_state
        snapshot = engine1.snapshot()

        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
        self.assertEqual(engine2.current_state, state_before)

    def test_restore_does_not_replay_any_sound_event(self) -> None:
        """Une reprise après crash doit être silencieuse -- pas de
        prep_start/shoot_start rejoué comme si l'étape venait de
        commencer."""
        engine1 = MatchEngine(IndoorMode(self._cfg()))
        engine1.tick(10)
        engine1.pop_pending_events()
        snapshot = engine1.snapshot()

        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
        self.assertEqual(engine2.pop_pending_events(), [])

    def test_restore_does_not_refire_an_already_fired_orange_warning(self) -> None:
        engine1 = MatchEngine(IndoorMode(self._cfg()))
        engine1.tick(10)
        engine1.tick(215)  # franchit le seuil orange, son déjà joué
        engine1.pop_pending_events()
        snapshot = engine1.snapshot()

        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
        engine2.tick(1)  # toujours en orange
        self.assertNotIn("warning_orange", engine2.pop_pending_events())

    def test_restore_preserves_emergency_state(self) -> None:
        engine1 = MatchEngine(IndoorMode(self._cfg()))
        engine1.tick(10)
        engine1.tick(50)
        engine1.emergency()
        engine1.pop_pending_events()
        state_before = engine1.current_state
        snapshot = engine1.snapshot()

        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
        self.assertEqual(engine2.current_state, state_before)
        self.assertEqual(engine2.current_state.phase, Phase.EMERGENCY)
        # Toujours gelé : un tick ne doit rien faire avancer en urgence
        engine2.tick(5)
        self.assertEqual(engine2.current_state, state_before)

    def test_restore_preserves_pause_state(self) -> None:
        engine1 = MatchEngine(IndoorMode(self._cfg()))
        engine1.tick(10)
        engine1.pause()
        engine1.pop_pending_events()
        snapshot = engine1.snapshot()

        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
        self.assertTrue(engine2.current_state)  # ne plante pas
        engine2.tick(5)  # gelé, ne doit rien faire avancer
        self.assertEqual(round(engine2.current_state.time_left, 1), 240.0)

    def test_snapshot_round_trips_through_a_plain_dict(self) -> None:
        """Le snapshot doit être sérialisable tel quel (ex. json.dumps),
        pas d'objet Python complexe qui échapperait à une sauvegarde
        disque -- voir fletchtime.server.match_server."""
        import json

        engine = MatchEngine(IndoorMode(self._cfg()))
        engine.tick(10)
        snapshot = engine.snapshot()
        # Ne doit pas lever -- confirme que tout est json-sérialisable
        roundtripped = json.loads(json.dumps(snapshot))
        engine2 = MatchEngine(IndoorMode(self._cfg()), restore=roundtripped)
        self.assertEqual(engine2.current_state, engine.current_state)

    def test_restore_accounts_for_real_downtime_via_wallclock_deadline(self) -> None:
        """Le cœur du mécanisme anti-retour-en-arrière : la reprise ne doit
        pas se contenter de la valeur time_left telle qu'enregistrée (qui
        devient périmée avec le temps), mais recalculer à partir de
        l'échéance murale -- pour que le temps où le serveur était
        indisponible (ex. redémarrage) soit lui aussi décompté, comme
        l'écran d'affichage l'a déjà fait de son côté en extrapolant
        localement pendant la coupure (voir display.html)."""
        from unittest.mock import patch

        with patch("fletchtime.engine.engine.time.time", return_value=1000.0):
            engine1 = MatchEngine(IndoorMode(self._cfg()))
            engine1.tick(10)  # RED -> GREEN
            engine1.tick(15)  # 240 - 15 = 225s restantes
            engine1.pop_pending_events()
            snapshot = engine1.snapshot()

        self.assertEqual(snapshot["wallclock_deadline"], 1225.0)

        # 8 vraies secondes se sont écoulées (ex. temps de redémarrage du
        # serveur) -- PAS via tick(), le temps qui passe réellement.
        with patch("fletchtime.engine.engine.time.time", return_value=1008.0):
            engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
            self.assertEqual(engine2.current_state.time_left, 217.0)  # 225 - 8, pas 225

    def test_restore_keeps_time_frozen_exactly_during_pause(self) -> None:
        """Pendant une pause, le décompte est gelé -- aucune échéance
        murale à calculer, et la reprise ne doit surtout pas décompter le
        temps réel passé pendant l'indisponibilité comme si le décompte
        avait continué."""
        from unittest.mock import patch

        with patch("fletchtime.engine.engine.time.time", return_value=1000.0):
            engine1 = MatchEngine(IndoorMode(self._cfg()))
            engine1.tick(10)
            engine1.pause()
            engine1.pop_pending_events()
            snapshot = engine1.snapshot()

        self.assertIsNone(snapshot["wallclock_deadline"])

        with patch("fletchtime.engine.engine.time.time", return_value=1050.0):  # 50s plus tard
            engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
            self.assertEqual(engine2.current_state.time_left, 240.0)  # inchangé

    def test_restore_marks_match_finished_after_an_outage_longer_than_time_left(self) -> None:
        """Une coupure plus longue que ce qui restait sur l'étape en cours
        marque le match terminé, plutôt que de figer time_left à 0 --
        sans ça, le tick normal suivant aurait déclenché le rattrapage
        automatique de tick() (pensé pour un simple ralentissement
        passager, pas une coupure de plusieurs minutes) et fait
        redémarrer le chrono sur l'étape suivante avec une durée fraîche,
        ce qui ressemblait exactement à "le chrono repart" du point de
        vue des archers."""
        from unittest.mock import patch

        with patch("fletchtime.engine.engine.time.time", return_value=2000.0):
            engine1 = MatchEngine(IndoorMode(self._cfg()))
            engine1.tick(10)
            engine1.tick(20)  # 220s restantes
            engine1.pop_pending_events()
            snapshot = engine1.snapshot()

        # 500 vraies secondes plus tard -- largement au-delà des 220s restantes
        with patch("fletchtime.engine.engine.time.time", return_value=2500.0):
            engine2 = MatchEngine(IndoorMode(self._cfg()), restore=snapshot)
            self.assertTrue(engine2.current_state.finished)
            self.assertEqual(engine2.current_state.time_left, 0.0)
            # Un tick normal supplémentaire ne doit rien faire avancer :
            # un match terminé reste terminé, pas de redémarrage du chrono.
            engine2.tick(0.2)
            self.assertTrue(engine2.current_state.finished)


class TestMatchEngineUndo(unittest.TestCase):
    """Annuler la dernière action manuelle : état exact au moment de l'appui."""

    def _en_tir(self) -> MatchEngine:
        engine = simple_indoor_engine()
        engine.next()  # préparation -> tir (120 s)
        engine.tick(50)  # il reste 70 s
        engine.pop_pending_events()
        return engine

    def test_rien_a_annuler_au_depart(self) -> None:
        engine = simple_indoor_engine()
        self.assertIsNone(engine.undo_action())
        before = engine.current_state
        self.assertEqual(engine.undo(), before)

    def test_annuler_un_next_rend_la_position_et_le_chrono_de_l_appui(self) -> None:
        engine = self._en_tir()
        avant = engine.current_state
        engine.next()  # appui maladroit : saute à la pause de fin de volée
        self.assertEqual(engine.current_state.phase, Phase.PAUSE)
        self.assertEqual(engine.undo_action(), "next")
        etat = engine.undo()
        self.assertEqual(etat, avant)
        self.assertEqual(etat.time_left, 70)

    def test_le_temps_passe_apres_l_appui_n_est_pas_deduit(self) -> None:
        # Choix « A » : les archers récupèrent le temps perdu pendant la
        # minute où personne n'a vu l'erreur.
        engine = self._en_tir()
        engine.next()
        engine.tick(30)  # 30 s s'écoulent (la pause ne décompte pas, mais le
        # même cas vaut pour un Next vers un autre pas chronométré)
        etat = engine.undo()
        self.assertEqual(etat.time_left, 70)

    def test_le_decompte_repart_apres_l_annulation(self) -> None:
        engine = self._en_tir()
        engine.next()
        engine.undo()
        self.assertEqual(engine.tick(10).time_left, 60)

    def test_annuler_est_silencieux(self) -> None:
        engine = self._en_tir()
        engine.next()  # émet end_of_volee, déjà « parti » côté serveur
        engine.undo()
        self.assertEqual(engine.pop_pending_events(), [])

    def test_annuler_ne_rejoue_pas_l_alerte_orange_deja_donnee(self) -> None:
        engine = self._en_tir()
        engine.tick(45)  # il reste 25 s : seuil orange (30 s) franchi
        self.assertIn("warning_orange", engine.pop_pending_events())
        engine.next()
        engine.undo()
        engine.pop_pending_events()
        engine.tick(1)
        self.assertNotIn("warning_orange", engine.pop_pending_events())

    def test_annuler_un_arret_relance_le_match_la_ou_il_en_etait(self) -> None:
        engine = self._en_tir()
        avant = engine.current_state
        engine.stop()
        self.assertTrue(engine.current_state.finished)
        self.assertEqual(engine.undo_action(), "stop")
        etat = engine.undo()
        self.assertFalse(etat.finished)
        self.assertEqual(etat, avant)

    def test_annuler_un_recommencer(self) -> None:
        engine = self._en_tir()
        avant = engine.current_state
        engine.restart()
        self.assertEqual(engine.undo_action(), "restart")
        self.assertEqual(engine.undo(), avant)

    def test_annuler_un_goto(self) -> None:
        engine = self._en_tir()
        avant = engine.current_state
        engine.goto(1, 2)
        self.assertEqual(engine.undo_action(), "goto")
        self.assertEqual(engine.undo(), avant)

    def test_un_goto_refuse_ne_laisse_rien_a_annuler(self) -> None:
        engine = simple_indoor_engine()
        with self.assertRaises(ValueError):
            engine.goto(9, 9)
        self.assertIsNone(engine.undo_action())

    def test_next_pendant_une_urgence_ne_laisse_rien_a_annuler(self) -> None:
        engine = simple_indoor_engine()  # historique vide au départ
        engine.emergency()
        engine.next()  # sans effet pendant une urgence
        self.assertIsNone(engine.undo_action())

    def test_next_apres_la_fin_du_match_ne_laisse_rien_a_annuler(self) -> None:
        engine = self._en_tir()
        engine.stop()
        engine.undo()  # vide l'historique de l'arrêt
        engine.stop()
        engine.next()
        # seul l'arrêt (action utile) est annulable, pas le Next sans effet
        self.assertEqual(engine.undo_action(), "stop")

    def test_on_remonte_plusieurs_actions_dans_l_ordre(self) -> None:
        engine = simple_indoor_engine()
        engine.next()
        e1 = engine.current_state
        engine.next()
        e2 = engine.current_state
        engine.next()
        self.assertEqual(engine.undo(), e2)
        self.assertEqual(engine.undo(), e1)

    def test_la_pause_est_restituee(self) -> None:
        engine = self._en_tir()
        engine.pause()
        engine.next()
        etat = engine.undo()
        self.assertEqual(etat.phase, Phase.GREEN)
        engine.tick(10)  # toujours en pause : le chrono ne bouge pas
        self.assertEqual(engine.current_state.time_left, 70)

    def test_l_historique_est_borne(self) -> None:
        from fletchtime.engine.engine import UNDO_DEPTH

        engine = simple_indoor_engine()
        for _ in range(UNDO_DEPTH + 5):
            engine.restart()
        n = 0
        while engine.undo_action() is not None:
            engine.undo()
            n += 1
        self.assertEqual(n, UNDO_DEPTH)


if __name__ == "__main__":
    unittest.main()
