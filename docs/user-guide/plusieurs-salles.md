# Plusieurs salles sur un même PC

Une installation de FletchTime fait tourner **une seule salle**. Pour en avoir
plusieurs en parallèle :

1. **Copie le dossier de FletchTime** une fois par salle (`salle-A/`, `salle-B/`...).
   Chacune a alors ses réglages, son match et son bouton d'urgence.
2. **Change les ports** : dans la fenêtre de chaque copie, écran **Réseau**, donne des
   nombres différents. Par exemple, `8000` et `8765` pour la salle A, `8001` et `8766`
   pour la salle B, puis **Appliquer**.
3. **Lance chaque copie.** Les écrans d'une salle utilisent l'adresse affichée dans la
   fenêtre de *cette* salle.

```{warning}
L'urgence n'arrête que la salle où elle est déclenchée.
```

Sous Windows, le pare-feu peut demander une autorisation pour chaque copie.
