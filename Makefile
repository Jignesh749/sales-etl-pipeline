run:
	python -m etl.generate_data
	python -m etl.pipeline
	python -m etl.quality
	python -m etl.report
test:
	pytest -q
