# Tek komutlu akışlar. Windows'ta make yoksa README'deki docker compose komutları kullanılabilir.
LAB = docker compose run --rm lab
TEX = docker build -q -t dtq-tex:1 docker/tex && docker run --rm -v "$(CURDIR)/makale:/w" -w /w dtq-tex:1

.PHONY: build test pilot experiments analyze paper down

build:
	docker compose build lab

test: build
	docker compose run --rm --entrypoint pytest lab -q

pilot: build
	$(LAB) run pilot

experiments: build
	$(LAB) run main
	$(LAB) run visibility
	$(LAB) run backlog
	$(LAB) run retry
	$(LAB) run race

analyze:
	$(LAB) analyze

paper:
	$(TEX) latexmk -xelatex -interaction=nonstopmode -halt-on-error main.tex

down:
	docker compose down
