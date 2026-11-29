"""
Agendador de Tarefas em Background (APScheduler) com disparos a cada 3 horas.
Inclui logging estruturado com rotação de arquivos e suporte a execução autônoma ininterrupta (48h+).
Sprint 2 - Dupla A (Card 8.7 / US-7, US-15).
"""

import sys
import signal
import os
import logging
import argparse
from logging.handlers import RotatingFileHandler
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from zoneinfo import ZoneInfo

# Garante que o diretório raiz esteja no sys.path mesmo ao rodar "python coleta/agendador.py"
_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from coleta.config import (
    INTERVALO_HORAS_PADRAO,
    MISFIRE_GRACE_TIME,
    LOG_FILE_PATH,
    LOG_MAX_BYTES,
    LOG_BACKUP_COUNT,
    require_production_pipeline_authorization,
    require_production_read_url,
)
from coleta.pipeline import PipelineColeta
from coleta.db import DatabaseManager
from coleta.monitor import executar_verificacao_completa

FUSO_EDITORIAL = ZoneInfo("America/Sao_Paulo")


def configurar_logging(nivel: int = logging.INFO) -> logging.Logger:
    """
    Configura o sistema de log registrando em arquivo rotativo (logs/coleta.log)
    e simultaneamente na saída padrão do console (stdout).
    """
    LOG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)

    formato = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(nivel)

    # Evita duplicação de handlers se chamada múltiplas vezes
    if not any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        file_handler = RotatingFileHandler(
            filename=str(LOG_FILE_PATH),
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(formato)
        file_handler.setLevel(nivel)
        root_logger.addHandler(file_handler)

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formato)
        stream_handler.setLevel(nivel)
        root_logger.addHandler(stream_handler)

    return logging.getLogger("coleta.agendador")


class AgendadorColeta:
    """
    Encapsula o APScheduler com tarefas a cada 3 horas e proteção contra concorrência.
    Projetado para execução contínua e autônoma sem vazamentos de memória ou interrupções.
    """

    def __init__(
        self,
        intervalo_horas: int = INTERVALO_HORAS_PADRAO,
        intervalo_minutos: int = 0,
        categoria_filtro: str = None,
        db_manager: DatabaseManager = None,
    ):
        self.intervalo_horas = intervalo_horas
        self.intervalo_minutos = intervalo_minutos
        self.categoria_filtro = categoria_filtro
        self.db = db_manager or DatabaseManager()
        self.pipeline = PipelineColeta(db=self.db)
        self.scheduler = BlockingScheduler()
        self.logger = logging.getLogger("coleta.agendador")

    def executar_tarefa_agendada(self) -> None:
        """Invólucro seguro para a execução da tarefa no agendador."""
        self.logger.info("Disparando tarefa agendada de coleta periódica...")
        try:
            metricas = self.pipeline.executar_ciclo(categoria_filtro=self.categoria_filtro)
            self.logger.info(
                "Ciclo concluído. Novas matérias: %d | Ignoradas: %d | Erros: %d | Status: %s",
                metricas["total_novas"],
                metricas["total_ignoradas"],
                metricas["total_erros"],
                metricas["status"],
            )
        except Exception as exc:
            self.logger.exception("Exceção não tratada durante o ciclo de coleta: %s", exc)

    def iniciar(self, executar_na_inicializacao: bool = True) -> None:
        """
        Inicia o agendador em modo contínuo (autonomia de 48h+).
        """
        require_production_pipeline_authorization()
        configurar_logging()

        # Determina o gatilho de intervalo
        if self.intervalo_minutos > 0:
            trigger = IntervalTrigger(minutes=self.intervalo_minutos)
            descricao_intervalo = f"{self.intervalo_minutos} minutos"
        else:
            trigger = IntervalTrigger(hours=self.intervalo_horas)
            descricao_intervalo = f"{self.intervalo_horas} horas"

        self.scheduler.add_job(
            func=self.executar_tarefa_agendada,
            trigger=trigger,
            id="job_coleta_agro",
            name="Coleta Periódica de Notícias do Agronegócio",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=MISFIRE_GRACE_TIME,
        )

        # Sprint 4 — Monitor de saúde dos portais (1x por dia)
        self.scheduler.add_job(
            func=executar_verificacao_completa,
            trigger="interval",
            hours=24,
            id="monitor_portais",
            name="Monitor de Saúde dos Portais",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=MISFIRE_GRACE_TIME,
        )

        # Execução diária no fuso editorial configurado explicitamente.
        def _executar_pipeline_diario_wrapper():
            try:
                from scripts.pipeline_diario import PipelineDiarioOrquestrador
                orq = PipelineDiarioOrquestrador(db=self.db)
                orq.executar_ciclo()
            except Exception as e:
                self.logger.exception("Falha ao executar pipeline diário das 05h30: %s", e)

        self.scheduler.add_job(
            func=_executar_pipeline_diario_wrapper,
            trigger=CronTrigger(hour=5, minute=30, timezone=FUSO_EDITORIAL),
            id="job_pipeline_diario_master_05h",
            name="Pipeline Diário Master The Agro News (05:30 America/Sao_Paulo)",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )

        # Captura de sinais para finalização limpa (Graceful Shutdown)
        def _handle_exit(signum, frame):
            self.logger.info("Sinal de encerramento recebido (%s). Finalizando agendador...", signum)
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)
            sys.exit(0)

        try:
            signal.signal(signal.SIGINT, _handle_exit)
            signal.signal(signal.SIGTERM, _handle_exit)
        except (ValueError, AttributeError):
            pass

        self.logger.info(
            "Agendador inicializado. Disparos configurados a cada %s. Pressione Ctrl+C para encerrar.",
            descricao_intervalo,
        )

        if executar_na_inicializacao:
            self.logger.info("Executando rodada inicial antes de aguardar o próximo disparo...")
            self.executar_tarefa_agendada()

        try:
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.logger.info("Agendador parado pelo usuário.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Agendador em Background da Coleta de Notícias - The Agro News"
    )
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="Executa um único ciclo de coleta imediatamente e encerra.",
    )
    parser.add_argument(
        "--categoria",
        type=str,
        default=None,
        choices=["brasil", "pecuaria", "business", "international"],
        help="Filtra a coleta por uma vertical específica (opcional).",
    )
    parser.add_argument(
        "--interval-hours",
        type=int,
        default=INTERVALO_HORAS_PADRAO,
        help=f"Intervalo entre disparos em horas (padrão: {INTERVALO_HORAS_PADRAO}h).",
    )
    parser.add_argument(
        "--interval-minutes",
        type=int,
        default=0,
        help="Intervalo entre disparos em minutos (para testes).",
    )
    parser.add_argument(
        "--no-run-on-start",
        action="store_true",
        help="Não executa a coleta imediatamente ao iniciar, apenas aguarda o primeiro intervalo.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Exibe as estatísticas do banco de dados e da última execução de coleta.",
    )
    parser.add_argument("--confirm-write", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")

    args = parser.parse_args(argv)
    if args.status and args.run_once:
        parser.error("--status e --run-once não podem ser usados juntos.")

    environment = os.getenv("TAN_ENV", "").strip().lower()
    if environment not in {"development", "test", "production"}:
        parser.error("Defina TAN_ENV explicitamente.")
    if args.status:
        if environment == "production":
            if not args.confirm_production_read:
                parser.error("production exige --confirm-production-read.")
            try:
                require_production_read_url()
            except (RuntimeError, ValueError) as exc:
                parser.error(str(exc))
    else:
        if not args.confirm_write:
            parser.error("coleta exige --confirm-write.")
        if environment == "production":
            if not args.confirm_production_write:
                parser.error("production exige --confirm-production-write.")
            try:
                require_production_pipeline_authorization()
            except RuntimeError as exc:
                parser.error(str(exc))

    logger = configurar_logging()
    db = DatabaseManager()

    if args.status:
        stats = db.obter_estatisticas()
        print("\n=== ESTATÍSTICAS DO BANCO DE DADOS TAN ===")
        print(f"Total de Artigos Armazenados: {stats['total_artigos']}")
        print("\nArtigos por Vertical / Categoria:")
        for cat, total in stats.get("artigos_por_categoria", {}).items():
            print(f"  - {cat.upper()}: {total}")
        print("\nArtigos por Portal (Top 10):")
        for portal, total in list(stats["artigos_por_portal"].items())[:10]:
            print(f"  - {portal}: {total}")
        print("\nÚltima Execução:")
        if stats["ultima_execucao"]:
            u = stats["ultima_execucao"]
            print(f"  - Início: {u['inicio_em']}")
            print(f"  - Término: {u['fim_em']} ({u['duracao_segundos']}s)")
            print(f"  - Status: {u['status']}")
            print(f"  - Encontradas: {u['total_encontradas']} | Novas: {u['total_novas']} | Ignoradas: {u['total_ignoradas']} | Erros: {u['total_erros']}")
        else:
            print("  Nenhuma execução registrada até o momento.")
        return 0

    if args.run_once:
        logger.info("Modo --run-once acionado. Executando um único ciclo de coleta...")
        pipeline = PipelineColeta(db=db)
        metricas = pipeline.executar_ciclo(categoria_filtro=args.categoria)
        print("\n=== RESUMO DO CICLO CONCLUÍDO ===")
        print(f"Início: {metricas['inicio_em']}")
        print(f"Fim:    {metricas['fim_em']} (Duração: {metricas['duracao_segundos']}s)")
        print(f"Status: {metricas['status']}")
        print(f"Matérias Encontradas: {metricas['total_encontradas']}")
        print(f"Novas Inseridas:      {metricas['total_novas']}")
        print(f"Ignoradas (Já no BD): {metricas['total_ignoradas']}")
        print(f"Erros/Falhas:         {metricas['total_erros']}")
        return 0

    agendador = AgendadorColeta(
        intervalo_horas=args.interval_hours,
        intervalo_minutos=args.interval_minutes,
        categoria_filtro=args.categoria,
        db_manager=db,
    )
    agendador.iniciar(executar_na_inicializacao=not args.no_run_on_start)
    return 0


if __name__ == "__main__":
    main()
