# Tek komutlu akışlar. Windows'ta make yoksa README'deki docker compose komutları kullanılabilir.
LAB = docker compose run --rm lab
# Yeni ölçümler kayıtlı sonuçlardan ayrı klasöre yazılır.
OUT ?= results/yeni
TEX = docker build -q -t dtq-tex:1 docker/tex && docker run --rm -v "$(CURDIR)/makale:/w" -w /w dtq-tex:1

.PHONY: build test pilot experiments analyze paper down

build:
	docker compose build lab

test: build
	docker compose run --rm --entrypoint pytest lab -q

pilot: build
	$(LAB) run pilot --out $(OUT)

experiments: build
	$(LAB) run main --out $(OUT)
	$(LAB) run visibility --out $(OUT)
	$(LAB) run backlog --out $(OUT)
	$(LAB) run retry --out $(OUT)
	$(LAB) run race --out $(OUT)

analyze:
	$(LAB) analyze

paper:
	$(TEX) latexmk -xelatex -interaction=nonstopmode -halt-on-error main.tex

down:
	docker compose down
