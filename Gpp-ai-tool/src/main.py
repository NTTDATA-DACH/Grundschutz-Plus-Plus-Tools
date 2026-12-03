"""
Main entry point for the OSCAL generation pipeline.

This script initializes the application's configuration and logging, then
starts the main processing pipeline. It is designed to be executed as the
entry point for the GCP Cloud Run job.
"""

import logging
import asyncio
import json
import argparse

import os
import sys

from constants import BUILD_VERSION
from utils.logger import configure_logging


async def main() -> None:
    """
    Orchestrates the OSCAL generation pipeline.

    This function executes the main steps of the pipeline based on the
    provided command-line arguments.
    """
    configure_logging()
    logger = logging.getLogger(__name__)

    parser = argparse.ArgumentParser(description="OSCAL Generation Pipeline")
    parser.add_argument("--version", action="version", version=f"Gpp-ai-tool {BUILD_VERSION}")
    parser.add_argument(
        "--fresh", action="store_true",
        help="Start over: regenerate existing outputs (same as OVERWRITE_TEMP_FILES=true).",
    )
    parser.add_argument(
        "--stage",
        type=str,
        required=False,
        choices=["stage_gpp", "stage_match_bausteine", "stage_profiles", "stage_ed23_baustein_abgleich",
                 "stage_ng_katalog", "stage_ED23_profiles_enhanced", "stage_base_process_enhanced",
                 "stage_ed23_anforderungen", "stage_ed23_relationen", "stage_ed23_satz_abdeckung",
                 "stage_prozessbausteine", "stage_standard_mapping"],
        help="The pipeline stage to execute. If not provided, the full pipeline will run.",
    )
    parser.add_argument(
        "--target", choices=["iso27001", "c5", "enisa-nis2", "all"], default="all",
        help="stage_standard_mapping: target standard (default: all; iso27001 needs the local corpus).",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="stage_standard_mapping: smoke run over the first N GS++ controls and N target criteria; "
             "the export goes to the run directory, not to hilfsdateien/.",
    )
    parser.add_argument(
        "--version-date", default=None,
        help="stage_standard_mapping: metadata version/last-modified date (YYYY-MM-DD, default today). "
             "Same date + same run directory = byte-identical output.",
    )
    parser.add_argument(
        "--check", choices=["full", "quick", "none"], default="full",
        help="stage_standard_mapping: full = judge model checks, then relations (expensive); "
             "quick = one cheap worker pass for verdict and relation; none = maker candidates as they are.",
    )
    parser.add_argument(
        "--soft", default=None, metavar="all|FILE",
        help="stage_standard_mapping with --check quick: second, softer pass that also accepts partial "
             "matches (check-status teilweise). 'all' = every control; FILE = JSON list of control ids.",
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be >= 1")
    if args.fresh:
        os.environ["OVERWRITE_TEMP_FILES"] = "true"
    # Imported after the CLI parse so `--version`/`--help` need no settings and no network.
    from config import app_config
    # LOG_LEVEL may come from .env (pydantic-settings), which never reaches os.environ.
    configure_logging(app_config.log_level)
    from pipeline import (
        stage_ED23_profiles_enhanced, stage_base_process_enhanced, stage_gpp, stage_match_bausteine,
        stage_profiles, stage_ed23_anforderungen, stage_ed23_relationen, stage_ed23_satz_abdeckung,
        stage_prozessbausteine, stage_ed23_baustein_abgleich, stage_ng_katalog, stage_standard_mapping,
        processing,
    )
    from clients.ai_client import usage_report
    if args.fresh:
        app_config.overwrite_temp_files = True
    logger.info(
        f"Gpp-ai-tool {BUILD_VERSION}: worker={app_config.gemini_model} "
        f"({app_config.maker_thinking_level}) judge={app_config.gemini_judge_model} "
        f"({app_config.checker_thinking_level}) "
        f"region={app_config.region} test={app_config.is_test_mode} fresh={app_config.overwrite_temp_files}"
    )

    try:
        if args.stage:
            logger.info(f"Starting OSCAL generation pipeline for stage: {args.stage}...")
            if args.stage == "stage_standard_mapping":
                await stage_standard_mapping.run_stage_standard_mapping(
                    args.target, limit=args.limit, fresh=args.fresh, version_date=args.version_date, check_mode=args.check,
                    soft_scope=(None if not args.soft else "all" if args.soft == "all"
                                else json.loads(open(args.soft, encoding="utf-8").read())),
                )
            elif args.stage == "stage_gpp":
                stage_gpp.run_stage_gpp()
            elif args.stage == "stage_match_bausteine":
                await stage_match_bausteine.run_stage_match_bausteine()
            elif args.stage == "stage_profiles":
                stage_profiles.run_stage_profiles()
            elif args.stage == "stage_ed23_baustein_abgleich":
                await stage_ed23_baustein_abgleich.run_stage_ed23_baustein_abgleich()
            elif args.stage == "stage_ng_katalog":
                stage_ng_katalog.run_stage_ng_katalog()
            elif args.stage == "stage_ED23_profiles_enhanced":
                await stage_ED23_profiles_enhanced.run_stage_ED23_profiles_enhanced()
            elif args.stage == "stage_base_process_enhanced":
                await stage_base_process_enhanced.run_stage_base_process_enhanced()
            elif args.stage == "stage_ed23_anforderungen":
                await stage_ed23_anforderungen.run_stage_ed23_anforderungen()
            elif args.stage == "stage_ed23_relationen":
                await stage_ed23_relationen.run_stage_ed23_relationen()
            elif args.stage == "stage_ed23_satz_abdeckung":
                await stage_ed23_satz_abdeckung.run_stage_ed23_satz_abdeckung()
            elif args.stage == "stage_prozessbausteine":
                await stage_prozessbausteine.run_stage_prozessbausteine()
        else:
            logger.info("No stage specified. Starting full pipeline execution...")
            await processing.run_full_pipeline()
    finally:
        # Per model: calls, tokens, cache hit rate, real USD — also after a failed run.
        usage_report(label=args.stage or "pipeline")
    logger.debug("OSCAL generation pipeline finished successfully.")


if __name__ == "__main__":
    asyncio.run(main())