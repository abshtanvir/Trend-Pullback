.PHONY: up down build logs shell test lint clean

up:
	docker-compose up -d

down:
	docker-compose down

build:
	docker-compose build

logs:
	docker-compose logs -f

shell:
	docker-compose exec api /bin/bash

test:
	docker-compose exec api pytest

lint:
	docker-compose exec api black .
	docker-compose exec api isort .

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

db-revision:
	docker-compose exec api alembic revision --autogenerate -m "$(msg)"

db-upgrade:
	docker-compose exec api alembic upgrade head
