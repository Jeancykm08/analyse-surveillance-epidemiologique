# make analyse  -> exécute toute l'analyse (SQL, qualité, indicateurs, signaux, figures, bulletin, tableau de bord)
# make tests    -> lance les tests automatisés
# make bulletin SEMAINE=2023-S30 -> bulletin d'une semaine donnée
PY ?= python3
export PYTHONPATH := src

analyse:
	$(PY) -m surveillance

bulletin:
	$(PY) -m surveillance --semaine $(SEMAINE)

tests:
	$(PY) -m pytest -q

tout: tests analyse
