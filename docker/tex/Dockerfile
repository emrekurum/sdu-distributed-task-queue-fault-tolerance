# Makalenin derlendiği imaj. Deney imajından ayrıdır.
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        texlive-xetex texlive-latex-extra texlive-publishers texlive-lang-european \
        texlive-pictures texlive-fonts-recommended texlive-science latexmk \
        fonts-liberation fonts-noto-core poppler-utils \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /w
