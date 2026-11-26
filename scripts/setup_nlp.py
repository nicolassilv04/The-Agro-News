"""
Script de instalação do spaCy e download do modelo pt_core_news_lg.
Sprint 4 — The Agro News.

Uso:
    python scripts/setup_nlp.py
"""

import subprocess
import sys


def instalar_spacy() -> None:
    print("[1/2] Instalando spaCy via pip...")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "spacy"],
        check=True,
    )
    print("     spaCy instalado com sucesso.\n")


def baixar_modelo() -> None:
    print("[2/2] Baixando modelo pt_core_news_lg...")
    subprocess.run(
        [sys.executable, "-m", "spacy", "download", "pt_core_news_lg"],
        check=True,
    )
    print("     Modelo pt_core_news_lg baixado com sucesso.\n")


def verificar_modelo() -> None:
    """Verifica se o modelo foi instalado corretamente."""
    try:
        import spacy  # noqa: PLC0415
        nlp = spacy.load("pt_core_news_lg")
        doc = nlp("Soja e milho lideram exportações do Brasil para a China.")
        entidades = [(ent.text, ent.label_) for ent in doc.ents]
        print("[OK] Verificação concluída.")
        print(f"     Entidades detectadas no texto de teste: {entidades}")
    except Exception as exc:
        print(f"[ERRO] Verificação falhou: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    print("=" * 55)
    print("  Setup NER — The Agro News  |  Sprint 4")
    print("=" * 55 + "\n")

    instalar_spacy()
    baixar_modelo()
    verificar_modelo()

    print("\n" + "=" * 55)
    print("  spaCy instalado com sucesso!")
    print("  Você já pode usar analise/ner_entidades.py")
    print("=" * 55)
