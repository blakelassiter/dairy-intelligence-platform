"""Dagster-dbt integration. Surfaces dbt models as Dagster assets.

Uses DbtProject to manage manifest generation and DbtCliResource for execution.
The dbt assets appear downstream of ingestion assets in the Dagit lineage graph.
"""

from pathlib import Path

from dagster import AssetExecutionContext
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

# Project paths
DBT_PROJECT_DIR = Path(__file__).parent.parent.parent / "dbt"

dbt_project = DbtProject(
    project_dir=DBT_PROJECT_DIR,
    profiles_dir=DBT_PROJECT_DIR,
)

# Prepare the manifest for development (runs dbt parse if needed)
dbt_project.prepare_if_dev()


@dbt_assets(
    manifest=dbt_project.manifest_path,
)
def all_dbt_models(context: AssetExecutionContext, dbt: DbtCliResource):
    """Run all dbt models as Dagster assets."""
    yield from dbt.cli(["build"], context=context).stream()
