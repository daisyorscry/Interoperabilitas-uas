.PHONY: run

run:
	FLASK_APP=main.py FLASK_ENV=development FLASK_RUN_PORT=8080 python -m flask run
