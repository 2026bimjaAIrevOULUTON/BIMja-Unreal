"""BIMja tools for Epic's Unreal MCP server (Unreal 5.8 and later).

Registered from init_unreal.py. With Tool Search on (the default), an agent reaches these
through the server's meta-tools: list_toolsets -> describe_toolsets("BIMjaArchVizToolset")
-> call_tool. Every tool returns a JSON string; errors are raised, which the client sees as
tool errors. Arguments that hold objects (options, select, spec) are JSON strings.
"""
import json

import unreal
import toolset_registry

from . import api


def _tool(mode_name):
    """tool_call with an access mode where the engine supports it, plain tool_call otherwise."""
    mode = getattr(getattr(unreal, "ToolAccessMode", None), mode_name, None)
    if mode is not None:
        try:
            return toolset_registry.tool_call(mode=mode)
        except TypeError:
            pass
    return toolset_registry.tool_call


READ, WRITE = _tool("READ"), _tool("WRITE")


def _j(result):
    return json.dumps(result, default=str)


@unreal.uclass()
class BIMjaArchVizToolset(unreal.ToolsetDefinition):
    """BIMja arch viz for BIM models, tuned for data centres. Start with archviz_from_datasmith."""

    @WRITE
    @staticmethod
    def archviz_from_datasmith(datasmith_path: str, options: str = "") -> str:
        """Run the whole arch viz flow on one Navisworks Datasmith export.

        Creates a level, imports the file, turns on Nanite, builds the BIMja material library,
        recognises data centre elements (racks, containment, CRAH, generators, trays, ...),
        applies materials, sets sun, sky and data hall lighting, and builds cameras and
        sequences for the data centre showcase. Returns a job id at once; poll job_status.

        Args:
            datasmith_path: Full path of the .udatasmith file on this PC.
            options: Optional JSON, for example {"lighting": "exterior_dusk", "render": "preview",
                "materials": "keep", "skip": ["nanite"], "lighting_overrides": {"north_yaw_deg": -90}}.

        Returns:
            JSON with job_id and the plan.
        """
        return _j(api.archviz_from_datasmith(datasmith_path, options))

    @READ
    @staticmethod
    def job_status(job_id: str = "") -> str:
        """Progress of a job from archviz_from_datasmith (stages done, current stage, errors).

        Args:
            job_id: The id returned when the job started; empty lists all jobs.

        Returns:
            JSON job record.
        """
        return _j(api.job_status(job_id))

    @READ
    @staticmethod
    def bimja_status() -> str:
        """Engine version, open level, mesh actor count, running jobs and available presets.

        Returns:
            JSON status.
        """
        return _j(api.status())

    @WRITE
    @staticmethod
    def import_datasmith(datasmith_path: str, destination: str = "/Game/BIMja/Imports",
                         include_lights: bool = False, include_cameras: bool = True) -> str:
        """Import a .udatasmith file into the current level, without the rest of the flow.

        Args:
            datasmith_path: Full path of the .udatasmith file.
            destination: Content folder for the imported assets.
            include_lights: Import lights from the export.
            include_cameras: Import saved viewpoints as cameras.

        Returns:
            JSON with actor and mesh counts and the Datasmith scene asset.
        """
        return _j(api.import_datasmith(datasmith_path, destination, include_lights, include_cameras))

    @WRITE
    @staticmethod
    def reimport_datasmith(scene_asset: str) -> str:
        """Update the level after a new export to the same .udatasmith path.

        Args:
            scene_asset: The Datasmith scene asset path returned by the import.

        Returns:
            JSON result. Run apply_material_rules afterwards.
        """
        return _j(api.reimport_datasmith(scene_asset))

    @WRITE
    @staticmethod
    def import_gltf(file_path: str, destination: str = "/Game/BIMja/Samples") -> str:
        """Import a glTF or GLB file into the level (used for the synthetic test model).

        Args:
            file_path: Full path of the .gltf or .glb file.
            destination: Content folder for the imported assets.

        Returns:
            JSON result.
        """
        return _j(api.import_gltf(file_path, destination))

    @READ
    @staticmethod
    def metadata_keys(limit: int = 60) -> str:
        """Datasmith metadata keys on the model with counts and example values.

        Args:
            limit: Most keys to return.

        Returns:
            JSON list of {key, count, examples}.
        """
        return _j(api.metadata_keys(limit))

    @READ
    @staticmethod
    def classify_model() -> str:
        """Count mesh actors per data centre category (racks, containment, CRAH, ...).

        Returns:
            JSON with counts per category; "other" holds what was not recognised.
        """
        return _j(api.classify_model())

    @READ
    @staticmethod
    def find_actors(select: str, limit: int = 50) -> str:
        """Find mesh actors with a select object.

        Args:
            select: JSON such as {"label": "^Rack"}, {"meta": {"Element_Category": "Cable Trays"}},
                {"material": "glass"}, {"any": [...]}, {"not": {...}}.
            limit: Most actors to list.

        Returns:
            JSON with the match count, actors and their combined bounds in cm.
        """
        return _j(api.find_actors(select, limit))

    @WRITE
    @staticmethod
    def create_material_library(folder: str = "/Game/BIMja/Materials", overwrite: bool = False) -> str:
        """Create the BIMja master materials and data centre finishes as Material Instances.

        Args:
            folder: Content folder for the library.
            overwrite: Rebuild instances that already exist.

        Returns:
            JSON with what was created.
        """
        return _j(api.create_material_library(folder, overwrite))

    @WRITE
    @staticmethod
    def apply_material_rules(rules: str = "datacentre", dry_run: bool = False) -> str:
        """Apply material rules to the level's mesh actors (first matching rule wins).

        Args:
            rules: "datacentre" for the built-in rules, a path to a rules JSON file, or JSON text.
            dry_run: Report what would change without changing anything.

        Returns:
            JSON report with counts per rule and unmatched examples.
        """
        return _j(api.apply_material_rules(rules, dry_run))

    @WRITE
    @staticmethod
    def export_material_rules(path: str) -> str:
        """Write the built-in data centre rules to a JSON file for editing.

        Args:
            path: Full path of the file to write.

        Returns:
            JSON with the path written.
        """
        return _j(api.export_material_rules(path))

    @WRITE
    @staticmethod
    def setup_lighting(preset: str = "exterior_day", overrides: str = "", interior_select: str = "") -> str:
        """Replace BIMja lighting with a preset: sun, sky, fog, clouds, ceiling lights, exposure.

        Args:
            preset: exterior_day, exterior_overcast, exterior_dusk or interior_data_hall.
            overrides: Optional JSON, for example {"sun": {"elevation_deg": 20}, "ev100": 12,
                "north_yaw_deg": -90, "location": {"lat": 25.2, "lon": 55.3},
                "datetime": "2026-12-21T10:30:00+04:00"}.
            interior_select: Optional JSON select; ceiling lights go over these actors' area.

        Returns:
            JSON with what was added.
        """
        return _j(api.setup_lighting(preset, overrides, interior_select))

    @WRITE
    @staticmethod
    def create_shot(spec: str) -> str:
        """Create a Cine Camera and Level Sequence for one shot.

        Args:
            spec: JSON. Types: hero, aerial, orbit (model bounds used when none given),
                walkthrough {"points": [[x,y],...], "floor_z": z, "speed_mps": 1.2},
                still {"location": [...], "target": [...]},
                aisle_walk and aisle_end_still (racks found automatically, or give "select").
                Units are cm. Add "name".

        Returns:
            JSON with the sequence path, frames and seconds.
        """
        return _j(api.create_shot(spec))

    @WRITE
    @staticmethod
    def data_centre_shots() -> str:
        """Build the data centre showcase shots that fit this model (approach, aerial, orbit,
        plant yard, data hall aisle, aisle walk, electrical room, cooling).

        Returns:
            JSON with the shots built and those skipped, with reasons.
        """
        return _j(api.data_centre_shots())

    @WRITE
    @staticmethod
    def render_sequences(sequences: str, preset: str = "preview", output_dir: str = "", overrides: str = "") -> str:
        """Render sequences with Movie Render Queue in the editor. Returns at once.

        Args:
            sequences: One sequence path, or a JSON list of paths.
            preset: preview, final_lumen, final_4k_lumen or stills_path_tracer.
            output_dir: Folder for the images; default <project>/Saved/BIMjaRenders/<level>.
            overrides: Optional JSON, for example {"resolution": [2560, 1440]}.

        Returns:
            JSON with the output folder and settings; follow with render_status.
        """
        return _j(api.render_sequences(sequences, preset, output_dir, overrides))

    @READ
    @staticmethod
    def render_status(output_dir: str = "") -> str:
        """Whether Movie Render Queue is rendering, job progress and files written.

        Args:
            output_dir: The output folder from render_sequences.

        Returns:
            JSON status.
        """
        return _j(api.render_status(output_dir))

    @WRITE
    @staticmethod
    def save_all() -> str:
        """Save the current level and everything under /Game/BIMja.

        Returns:
            JSON result.
        """
        return _j(api.save_all())
