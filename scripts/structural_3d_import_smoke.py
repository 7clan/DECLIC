"""Import-only smoke test for the source-to-3D audit dependencies.

The audit itself is an opt-in CLI with required source/model environment variables;
never import that side-effectful script in CI just to check its dependencies.
"""
from app.structural_scene3d import (
    Blueprint, Graph, Critique, assemble_payload, mapping_diagnostics,
    assembly_yield, functional_interface_audit, silhouette_geometry_audit,
    MissingPartsPatch, missing_components, merge_missing_parts,
    merge_missing_parts_partial, repair_missing_parts_delta,
    require_component_coverage, EmptyGeometryPatch, empty_physical_components,
    merge_empty_geometry, anchor_inventory, normalize_duplicate_anchors,
    normalize_equation_anchor_refs, normalize_behavior_anchor_refs,
    DiscoveryPatch, promote_discoveries, preserve_provenance,
    preserve_refinement_interfaces, classify_spatial_assembly_groups,
    reconcile_discovery_items, GeometrySchemaPatch, geometry_schema_isolation,
    apply_geometry_schema_patch,
)
from app.physical_behavior import PhysicalBehaviorModel, behavior_diagnostics, compile_bound_behavior
from app.mechanism_compiler import MechanismGraph, compile_mechanism, scoped_declaration_change, audit_mechanism_declaration
from app.mechanism_repair import DeclarationRepairPatch, normalize_declaration, full_audit, repair_scope, repair_transaction, measured_span_inventory
from app.coincident_joints import normalize_pin_observations, pin_geometry_guidance, pin_sample_audit, pin_ids
from app.spatial_interfaces import BehaviorProposal, reconcile, verify_rest_frames
from scripts.behavior_audit_metrics import summarize_frames, compare_frames
from app.causal_diagnostics import summarize as summarize_causal, moving_guide_reference_audit
from app.endpoint_consistency import endpoint_audit, dynamic_audit, compare_residuals
from app.behavior_patch import (
    BehaviorPatchProposal, apply_patch, schema_scope, physical_scope,
    normalize_telemetry, ownership_repair_guidance, parse_lenient_patch,
    retry_scope, primitive_repair_examples, motion_only_scope,
    rigid_joint_repair_guidance,
)
from app.gemini_retry import post_gemini_with_retry, RequestPacer, structured_generation_config
from app.kinematic_chain import KinematicChainPatch, chain_scope, apply_chain_patch, downstream_motion_gain, select_chain_candidate
from app.rigid_geometry_repair import (
    RigidGeometryPatch, geometry_repair_scope, apply_geometry_patch,
    geometry_rest_verification, unchanged_motion, select_geometry_candidate,
)
from app.source_review_routing import select_source_review_models, try_source_review_models
from app.candidate_selection import (
    candidate_score, select_candidate, rigid_ids, choose_refinement,
    motion_only_selection, choose_combined_variant, motion_repair_eligibility,
)
from app.source_equations import (
    EquationContract, audit_equations, parse_equation_items,
    apply_equation_item_patch, EquationItemPatch, measurement_binding_inventory,
    EquationQuantityReview, quantity_compatibility,
)
from app.behavioral_review import (
    SourceProcess, SourceContractReview, BehavioralCritique, evaluate_process,
    combine_review, static_rotation_checks, audit_source_contract,
    reconcile_source_review, SourceProcessPatch, parse_source_items,
    apply_source_item_patch, repair_redundant_actor_static_conditions,
    parse_source_review_items, reconcile_source_review_items,
    ActorCoveragePatch, component_mechanism_coverage, merge_actor_coverage,
    QuantitativeTravelReview, quantitative_completeness, merge_quantitative_travel,
    QuantitativeSecondLookReview, quantitative_second_look_scope,
    add_sequential_rotation_floors, audit_linear_advisories,
)

def main():
    print("source-to-3D dependency imports: OK")

if __name__ == "__main__":
    main()
