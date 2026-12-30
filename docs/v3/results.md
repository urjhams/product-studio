# Version 3.0.0: results

Written 2026-12-01 at the end of the stack (layer 36), on top of commit 173fcc9. It says what each layer was gated on, which tests prove it, which questions are still open, and what was not checked. It is a record, not a promise: read "Not verified" first.

Brought to layer 46 on 2026-12-01, the same day: the builder reviewed the stack before any push, and layers 37 to 46 answer that review. The rows, the sent-back list, the question states and "Not verified" below include them.

## The gate

Every layer ended on `python3 -m pytest -q` and `python3 scripts/validate_bundle.py`, both green. Layer 36 ran both again on the final commit. The stack has 17 test files and 594 test functions plus the ones added by layer 36. At layer 36 the context budget measures: always loaded 1481 of 1500 tokens, `ideation-lab` before work 5999 of 6000 (event), the longest agent brief 399 of 400 words. No ceiling was raised.

From layer 37 on, the gate is wider, because the gate above missed two defects (see "What the gate at layer 36 missed"): the whole suite, `validate_bundle.py`, `python3 evals/run.py replay event`, `replay production` and `policy`, and the validator and the three evals again under `/usr/bin/python3` (3.9.6). At layer 48 the suite has 19 test files and 638 tests, all passing on Python 3.12. The orchestrator ran this gate itself on layers 42, 43, 44 and 46, not only the implementer.

## Per layer

The gate column is what the layer's own gate required (spec 8.2 for the order it sits in). The tests column names tests added by that commit, in `tests/`. Layers 00 and 03 are documents.

| Layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 00 | `15a9b60` | plan, spec and open questions written; no code | none (documents) |
| 01 | `240987a` | unit suite; approval parsing table | test_studio: test_approval_parsing, test_a_ruling_is_stored_verbatim_and_asked_once, test_a_hedged_approval_is_not_approved_and_is_asked_again |
| 02 | `9dd2e03` | unit suite; the anchoring test (seal before any generator) | test_ideation: test_no_generator_is_logged_before_the_seal, test_a_seal_is_written_once, test_check_fails_without_a_seal_and_with_a_late_one |
| 03 | `56f6242` | plan and spec brought to rev 8; no code | none (documents) |
| 04 | `cacdf94` | unit suite; a version 2 file with `mvp` loads as `prototype` | test_studio: test_mvp_is_read_as_prototype_everywhere_and_written_nowhere, test_a_version_2_project_file_with_mvp_loads_as_prototype_and_saves_so; test_ideation: test_a_lock_without_a_validation_question_or_a_kill_metric_fails |
| 05 | `489f69f` | unit suite; the validator checks the command file | test_studio: test_a_definition_is_replaced_only_with_supersede; test_bundle: test_a_missing_wait_what_command_fails |
| 06 | `ee8a866` | unit suite | test_ideation: test_a_reference_row_needs_what_we_take_tokens_and_a_date |
| 07 | `948e1c8` | unit suite | test_ideation: test_it_writes_the_borrowed_rows_with_their_class, test_a_borrowed_row_without_a_known_class_fails_and_writes_nothing; test_studio: test_research_only_blocks_and_open_classes_pass |
| 08 | `653d234` | event replay: 20 leaf slices, checkpoints, promotion, no pull request | test_replay: test_twenty_leaf_slices_land_with_no_pull_request_and_one_review_per_checkpoint; test_land: test_a_sensitive_path_is_refused_and_sent_to_a_pull_request, test_a_failing_free_gate_commits_nothing, test_promote_moves_the_default_branch_only_to_the_last_checkpoint |
| 09 | `d7d82a2` | spine classifier fixtures | test_merge_policy: test_the_classifier_reads_the_file_list, test_a_spine_stack_carries_one_message_per_finding; test_land: test_a_leaf_doubt_goes_to_the_fixer_and_is_never_stacked |
| 10 | `a5495a0` | report: at most 3 questions, interrupt classes | test_land: test_the_report_shows_at_most_three_briefs_with_both_answers, test_thirty_slices_give_at_most_three_interrupts_and_a_rate; test_studio: test_an_interrupt_names_one_of_four_classes |
| 11 | `b681c42` | a parked question blocks only its lane or slice | test_hooks_team: test_an_open_q_blocks_a_named_slice_only, test_other_lanes_and_closed_questions_go_on; test_studio: test_park_appends_numbered_open_entries_with_the_settling_act |
| 12 | `3cfe3d1` | production replay and the six spine fixtures | test_replay: test_production_lands_a_leaf_stacks_a_spine_and_asks_when_unpinned; test_merge_policy: test_the_six_spine_fixtures, test_a_taste_pass_lands_with_the_before_and_after_pair |
| 13 | `3c51e49` | isolation floor: secret deny rules, sandbox by state | test_modules: test_every_state_denies_reading_and_editing_the_secret_paths, test_the_production_scaffold_stops_when_the_sandbox_cannot_start; test_studio: test_an_allowlist_that_opens_every_host_is_refused |
| 14 | `b6ccb65` | run trace, one line per run | test_studio: test_run_records_the_given_fields_and_leaves_the_rest_out, test_the_trace_is_git_ignored_even_in_a_project_made_before_it_existed; test_land: test_a_merge_is_traced_as_landed_with_its_verdicts_and_commit |
| 15 | `f33e443` | context budget passes on the P0 layers | test_bundle: test_an_always_loaded_sum_over_1500_tokens_fails, test_a_state_reference_that_pushes_a_skill_over_6000_tokens_fails_for_that_state_only, test_an_event_or_prototype_reference_that_points_at_a_production_reference_fails |
| 15a | `035ef54` | an independent review of the P0 layers broke five of seven safety claims; all ten findings and Q-017 closed | test_land: test_a_project_file_edited_in_the_checkout_is_not_the_policy_of_a_commit, test_the_integration_branch_named_in_the_checkout_must_be_the_one_its_own_file_names, test_promote_moves_only_to_a_tag_the_checkpoint_recorded_and_pushed; test_modules: test_the_bash_guard_follows_indirect_reads; test_hooks_team: test_a_parked_question_blocks_by_its_tokens_with_or_without_a_team_file |
| 16 | `d89ba90` | unit suite; the replays still pass; budget holds | test_merge_policy: test_the_verifier_table; test_hooks_guards: test_only_the_verifier_records_a_verifier_result; test_modules: test_only_a_state_with_a_verifier_installs_its_agent |
| 17 | `3a43e56` | revert-and-rerun status table; the replay runs it for real | test_mutation_check: test_the_status_table, test_a_test_that_fails_with_the_change_reverted_pins_it, test_the_working_tree_is_never_touched; test_replay |
| 18 | `d526f32` | unit suite | test_citation_check: test_production_fails_on_an_unresolved_id_and_names_it, test_event_and_prototype_do_not_check; test_hooks_gates: test_an_unresolved_citation_blocks_when_the_profile_says_all |
| 19 | `3f542a8` | unit suite | test_team_check: test_slice_rules, test_ten_slices_under_one_feature_pass_and_other_features_count_apart; test_hooks_team: test_a_slice_that_failed_its_gate_three_times_goes_back_to_decide |
| 20 | `fdd58ec` | unit suite | test_merge_policy: test_a_block_beats_a_persons_approval; test_studio: test_check_prints_pass_warn_block_and_unchecked_and_exits_one_on_a_block, test_the_event_state_has_no_constraints_file |
| 21 | `16a3065` | unit suite | test_land: test_a_hedge_is_not_an_approval_and_asks_once_more, test_a_change_request_becomes_a_fix_task, test_an_agent_comment_after_the_builder_means_no_new_answer |
| 22 | `7b3cd22` | unit suite | test_land: test_ready_for_human_is_refused_without_a_brief_and_set_with_one, test_a_comment_from_a_stranger_is_listed_and_never_read_as_the_builder, test_a_comment_body_never_becomes_shell_syntax_in_a_printed_command; test_team_check: test_a_missing_task_row_fails_and_an_event_project_is_not_checked |
| 23 | `4f4d197` | unit suite; budget holds | test_modules: test_only_production_installs_the_doubt_agent_and_it_cannot_write, test_the_sources_rule_is_in_both_correctness_lenses_and_the_pull_request_body |
| 24 | `35cb7de` | unit suite; production replay still passes | test_land: test_a_ui_commit_that_names_no_behavior_is_refused, test_a_ui_commit_with_no_proof_is_refused_and_one_with_a_proof_lands; test_merge_policy: test_a_taste_change_without_a_proof_is_a_doubt_and_never_lands_on_its_own |
| 25 | `f539bed` | unit suite on synthetic runs | test_studio: test_the_auto_land_rate_is_leaf_runs_only_and_at_or_under_sixty_is_below_target, test_questions_rulings_and_the_last_report_marker |
| 26 | `3699104` | the README matrix is the generated ledger | test_bundle: test_the_readme_matrix_is_the_ledger, test_a_hook_without_answers_fails, test_removing_a_mechanism_removes_its_ledger_row |
| 27 | `c879eff` | the kit builds in an empty repository | test_studio: test_it_writes_the_kit_in_an_empty_repository, test_a_repository_with_product_code_is_refused_and_left_alone, test_the_key_check_is_a_stub_that_fails_and_never_prints_a_key |
| 28 | `baca4f8` | unit suite on a replayed `signals.jsonl` | test_studio: test_the_weights_and_thresholds_are_the_spec_table, test_two_declines_silence_the_concept_for_thirty_days, test_it_is_on_after_an_event_and_says_nothing_until_signals_exist |
| 29 | `fd94f7d` | dry-run release: `land.py release` and the `promote` refusal | test_land: test_promote_refuses_without_a_release_plan_and_names_what_is_missing, test_release_prints_the_default_answer_as_one_brief; test_studio: test_twenty_clean_leaf_landings_lower_the_sample_to_one_in_ten, test_one_escaped_defect_resets_that_type_only_and_prints_the_check_to_write |
| 30 | `af4dda5` | unit suite | test_studio: test_one_session_in_five_without_friction, test_done_records_one_change_per_checkpoint, test_the_word_currently_is_refused_in_what_the_script_writes |
| 31 | `e8283e6` | unit suite | test_studio: test_a_changed_model_id_queues_exactly_one_brief_and_a_repeat_adds_none, test_the_command_takes_from_and_to_and_removes_nothing; test_modules: test_the_hook_queues_one_brief_for_a_model_pair_and_nothing_for_a_repeat |
| 32 | `d0661b5` | unit suite | test_merge_policy: test_a_change_to_the_loop_is_never_merged_under_any_policy; test_land: test_a_commit_to_the_loop_itself_is_refused_it_is_a_pull_request; test_studio: test_a_patch_needs_a_failure_that_happened_twice, test_consolidate_flags_and_never_fixes |
| 33 | `9e741b8` | unit suite | test_modules: test_a_labelled_script_is_denied_until_the_marker_names_it, test_a_bash_command_cannot_write_the_marker, test_the_private_guard_follows_the_state_and_real_user_data; test_studio: test_the_ledger_sums_and_the_cap_stops_the_call_that_would_pass_it |
| 34 | `b94b8e8` | unit suite | test_studio: test_teach_back_is_asked_only_for_a_marked_concept_and_recorded_with_its_signal |
| 35 | `173fcc9` | unit suite; `bench` refuses to run before 30 recorded slices | test_studio: test_it_refuses_below_thirty_slices, test_the_table_counts_and_calls_ties_by_margin, test_plan_stops_at_the_money_interrupt_and_changes_nothing |
| 36 | `e843b4e` | release gate: three manifests agree on 3.0.0, results cover every layer and every Q- | test_release (new) |
| 37 | `f8ca86e` | the replays and the validator pass under Python 3.9.6 | test_python_floor (new): test_the_minimum_is_declared_once, test_replays_pass_on_the_minimum_python, test_land_splits_at_the_first_double_dash_itself |
| 38 | `5420b53` | a replay fails when the report says "Human load: unavailable" | test_replay: test_the_replays_pass_on_the_system_python; test_land: test_the_summary_says_how_to_get_a_missing_studio_py_back |
| 39 | `10cb200` | the validator fails a missing protected sentence and warns at 90% of a ceiling | test_bundle: test_a_protected_sentence_that_is_missing_or_altered_fails, test_the_pinned_safety_floor_is_protected, test_a_measure_at_90_percent_of_its_ceiling_warns_and_does_not_fail |
| 40 | `f61a8cb` | wider gate; D-001 | the `env.example` and secret-path cases in test_hooks_gates, test_modules and test_studio |
| 41 | `eca3834` | wider gate; D-002 | test_studio: test_a_project_file_from_before_layer_41_loads_with_the_sandbox_on, test_a_prototype_with_real_user_data_requires_the_sandbox_and_an_event_does_not; test_modules: test_an_on_sandbox_that_cannot_start_warns_and_installs |
| 42 | `2627cda` | wider gate; D-003 | test_studio: test_init_writes_a_number_only_with_a_check_command, test_a_number_given_with_no_check_is_refused, test_check_names_each_numbered_row_with_no_check_and_fails |
| 43 | `9fc7d92` | wider gate; D-004 | test_merge_policy: test_the_routing_table, test_on_a_spine_change_no_finding_is_filtered; test_land: test_a_low_finding_goes_to_the_retro_log_once_per_commit, test_a_finding_outside_the_diff_becomes_a_ticket_and_the_command_is_printed_not_run |
| 44 | `8456344` | wider gate; D-005 | test_land: test_a_checkout_policy_that_always_merges_does_not_decide, test_a_checkout_land_py_without_the_gate_comparison_does_not_decide, test_the_marker_set_by_hand_does_not_skip_the_base_copy; test_hooks_guards: test_land_py_is_refused_while_the_checkouts_scripts_differ_from_the_integration_branch |
| 45 | `9f6a48e` | the whole suite and both replays, run with `TMPDIR` set to an empty folder, leave nothing in it | none (a cleanup in test_studio) |
| 46 | `7d7dcba` | wider gate; Q-035 | test_land: test_a_block_row_with_no_bar_stops_promote_and_release_and_names_both_ways_out, test_a_ruled_none_a_checked_number_or_a_warn_row_does_not_stop_promote; test_studio: test_force_keeps_the_rows_a_call_does_not_name |
| 47 | `4bd3955` | documents only; the wider gate ran once more on it | none (documents) |
| 48 | `0409f01` | wider gate; D-004 narrowed | test_merge_policy: test_without_a_fixer_nothing_is_routed, two ROUTING_TABLE rows (D-004 narrowed); test_land: test_without_a_fixer_no_retro_log_and_no_ticket_is_written |

## v3.1

Fifteen layers on d6bc6b8, the merge of pull request #18 into `dev`: thirteen for the items of the builder's order, one for a note the builder answered "ok cover it" (D-017) and one for a note answered "handle this" (D-018). The decisions are D-006 to D-018 in `docs/v3/DECISIONS.md`. Each was gated twice on the wider gate: by its implementer in the worktree, and by the orchestrator on a separate checkout of the commit. None was sent back. At layer 3.1-15 the suite has 19 test files and 668 tests, all passing on Python 3.12; the validator, both replays and the policy eval pass on 3.12 and under `/usr/bin/python3` (3.9.6).

The budget after v3.1, from `validate_bundle.py --budget`: always loaded 1481 of 1500 tokens (unchanged), `ideation-lab` before work 5981 of 6000 (event; it was 5972, layer 3.1-14 added a clause to the lock template), `review-loop` before work 4708 of 6000 (it was 4699), `product-studio` before work in production 5218 of 6000 (it was 5161; layer 3.1-15 added two sentences to `production-state.md`), the `lens-taste` brief 374 of 400 words (it was 361; layer 3.1-06 added the genre sentence). Layer 3.1-14 added the lock to the list of intent files in one line of `skills/review-loop/SKILL.md`. No ceiling was raised, no lens was added.

| v3.1 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.1-01 | `c7c4ee2` | wider gate; D-006 | test_ideation: test_the_win_row_and_a_reason_for_every_not_applicable_row, test_the_template_carries_the_win_row |
| 3.1-02 | `5af32ed` | wider gate; D-007 | test_ideation: test_first_value_within_n_seconds_is_set_at_lock, test_bh001_then_names_n_and_no_account_no_key_and_sample_data; test_merge_policy: test_hero_flows_are_read_from_behaviors |
| 3.1-03 | `be3b0a1` | wider gate; D-008 | test_ideation: test_copyleft_is_a_class_and_a_borrowed_row_names_what_it_embeds, test_a_map_without_the_embeds_column_says_what_to_add; test_studio: test_copyleft_blocks_a_closed_distributed_app_unless_the_builder_overrules_it |
| 3.1-04 | `0ab56d4` | wider gate; D-009 | test_ideation: test_a_prototype_lock_needs_a_return_reason_and_a_deletion_test |
| 3.1-05 | `edf22d8` | wider gate; D-010 | test_ideation: AiTierTests |
| 3.1-06 | `ca97c9e` | wider gate; D-011 | test_ideation: test_a_genre_name_needs_two_or_three_yes_no_statements; test_modules: test_the_taste_lens_reads_the_genre_statements_of_the_lock |
| 3.1-07 | `b42d88a` | documents only; the wider gate ran once more on it | none (documents) |
| 3.1-08 | `3c4b589` | wider gate; D-008 | test_studio: test_gpl_or_agpl_in_the_licence_or_embeds_cell_counts_as_copyleft |
| 3.1-09 | `f4ae9d1` | wider gate; D-012 | test_studio: test_copyleft_blocks_a_closed_distributed_app_unless_the_builder_overrules_it, test_gpl_or_agpl_in_the_licence_or_embeds_cell_counts_as_copyleft; test_ideation: test_an_idea_that_failed_a_gate_is_never_locked_silently |
| 3.1-10 | `1710791` | wider gate; D-013 | test_merge_policy: test_bh001_says_hero_no_is_a_doubt_in_prototype_and_production, test_the_behaviors_template_writes_hero_yes_for_bh001; test_land: test_bh001_hero_no_on_the_base_is_a_doubt_on_any_pull_request, test_a_ui_commit_is_refused_while_bh001_says_hero_no |
| 3.1-11 | `02c327e` | wider gate; D-014 | test_studio: test_lgpl_is_flagged_with_its_obligation_and_never_blocks |
| 3.1-12 | `0d99d4a` | wider gate; D-015 | test_ideation: test_an_empty_table_passes_only_with_the_line_no_ai_component_on_its_own, test_the_template_with_only_its_placeholder_row_deleted_still_fails |
| 3.1-13 | `e13b747` | wider gate; D-016 | test_release: test_all_three_manifests_say_3_1_0, test_the_readme_lists_what_a_3_0_0_lock_must_add |
| 3.1-14 | `b83f3f0` | wider gate; D-017 | test_studio: test_only_a_landed_exemption_lifts_a_block, test_only_a_landed_exemption_silences_the_lgpl_flag_in_block_mode; test_merge_policy: a lock row in SPINE_FIXTURES; test_land: the lock case in test_paths_are_read_from_the_repository_root_wherever_commit_runs |
| 3.1-15 | `28d9683` | wider gate; D-018 | test_studio: test_a_dropped_or_retyped_row_blocks_until_the_change_has_landed, test_the_licence_table_is_a_spine_path_in_production_only; test_merge_policy: a row in the table |

What v3.1 changes for a project that already has a lock: `ideation.py check --lock` now fails a lock written before it until the completion bar has BH-012, the leverage map has its "AI tier" section and its Embeds column, and a prototype lock has "Return reason", "Deletion test" and "First value within". Nothing migrates an old lock; the messages say what to add. The README section "Migrating from 3.0.0" lists the fields by file.

Not verified in v3.1:

- No model-backed eval ran. The ideation flows that write these templates (`flow ideation-pro`, `flow ideation-max`) and a taste review with a genre were not run, so no run shows an agent filling the new rows or the lens quoting a genre statement.
- The copyleft check ran on fixtures only, never on a real leverage map. `studio.py licences` reads GPL and AGPL by name in the Licence and Embeds cells; any other copyleft licence still depends on the class the writer of the row gives.
- Each D- entry has a bullet "A reading, not the ruling" for what the item's words did not decide. The builder confirmed the readings of D-007, D-008 and D-010, with changes (D-013, D-014, D-015). The readings of D-006, D-009, D-011, D-012 and D-013 to D-018 are not confirmed.
- The exemption is read from a local ref, `origin/<integration>`, in a scratch git repository whose ref was set with `git update-ref`, never from a real remote after a real pull request merge (D-017). Nothing fetches, so a stale `origin/<integration>` is read as it is.
- What D-018 does not catch: an asset that was never listed in `docs/ATTRIBUTION.md` (a new package is already spine through the dependency manifests; a vendored file or a model weight is not); a row dropped or retyped while the project was a prototype, which has already landed when the state becomes production; a row classed permissive with cells that do not name GPL or AGPL, and the leverage map, which the agent still writes. The landed table is read from a local ref, so it can be stale or moved by hand, as in D-017.
- The manifests say 3.1.0 from layer 3.1-13. The migration list in the README was checked against `check --lock` on a lock built from the 3.0.0 templates, in a scratch folder, and not on a real project.

## v3.2

Six layers on b82e07c, the merge of pull request #19 into `dev`, one per item of the order; merged into `dev` as pull request #21 (230ae22). The decisions are D-019 to D-024 in `docs/v3/DECISIONS.md`. Each layer passed the wider gate in its worktree, and from layer 3.2-01 on each push to the pull request ran the same gate in CI (see "CI runs" below). The budget after v3.2 is in D-024.

| v3.2 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.2-01 | `e2c7bd6`, `0bc013b` | wider gate; CI run 46726925053 failed on one test (registries in file-system order), the fix `0bc013b` passed in run 46729687191; D-019 | test_release: test_the_gate_pins_its_actions_reads_only_and_times_out_every_job, test_the_gate_check_fails_each_broken_shape; test_studio: test_discover_adds_the_registries_of_the_manifests_it_finds |
| 3.2-02 | `ce2238a` | wider gate; CI run 46731413418; D-020 | test_bundle: test_the_build_file_counts_for_product_studio_and_not_for_ideation_lab, test_a_state_file_that_grows_counts_for_both_skills_and_the_build_file_names_no_production_reference, test_the_before_work_numbers_stay_at_or_under_the_v3_2_layer_2_targets; test_ideation: ReferenceNamingTests |
| 3.2-02b | `f6f9ce9` | wider gate; CI run 46736022135; D-022 | test_bundle: test_team_forge_counts_the_state_file_and_the_build_file_in_event_and_prototype |
| 3.2-03 | `e839a81` | wider gate; no CI run of its own, it was pushed with `f6f9ce9`; D-021 | test_studio: test_a_licence_exception_names_the_library_when_the_row_names_one, test_a_component_only_line_that_is_not_landed_still_gets_the_library_message, test_a_licence_text_counts_as_copyleft_by_name_unless_the_order_lifts_it |
| 3.2-04 | `3f50bc4` | wider gate; CI run 46739536652: suite passed, floor cancelled when the next push started run 46741168935; D-023 | test_release: ProjectGateTest (8 tests) |
| 3.2-05 | `1b630d0` | wider gate; CI run 46741168935; D-024 | test_release: test_all_three_manifests_say_3_2_0, test_the_gate_never_runs_on_pull_request_target, test_the_readme_lists_what_a_3_1_0_project_must_change, test_the_spike_result_is_written_in_the_leverage_map_and_never_in_the_lock; test_ideation: SealGraderTests |

## v3.3

Nine layers on 230ae22, the merge of pull request #21 into `dev`: notes 1 to 4 of the v3.2 review (3.3-01 to 3.3-04), then items 1 to 4 of the v3.3 order and the builder's answers of 2026-12-02. The decisions are D-025 to D-033. Pull request #22 held all nine and was merged into `dev` on 2026-12-02 (4f502b9), and pull request #23, "Release 3.3.0", took `dev` to `main` the same day (0f8f670). Layers 3.3-05 to 3.3-09 were pushed with `6441921` and have no CI run of their own: their gate is the wider gate, run on the machine of the build, and the run at `6441921`. At layer 3.3-11 the suite has 19 test files and 739 tests (1,350 subtests), all passing on Python 3.12; the validator, both replays and the policy eval pass on 3.12 and under `/usr/bin/python3` (3.9.6).

| v3.3 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.3-01 | `a2d196a` | wider gate; CI run 46745754706; D-025 | test_bundle: test_team_forge_counts_the_production_state_file_in_production_only |
| 3.3-03 | `ade2809` | wider gate; no CI run of its own, it was pushed with `427cbf5`; D-027 | test_release: test_the_gate_runs_the_commands_of_the_fetched_branch_not_those_of_the_checkout |
| 3.3-04 | `427cbf5` | wider gate; CI run 46747819523; D-028 | test_merge_policy: three rows of the policy table |
| 3.3-05 | `d231bc4` | wider gate; no CI run of its own, it was pushed with `6441921`; D-026 | test_bundle: test_the_first_run_rows_count_what_a_first_run_reads_and_the_before_work_rows_do_not, test_a_first_run_over_6000_tokens_fails_on_a_first_run_only_in_the_state_that_reads_the_file, test_a_first_run_is_told_when_to_read_the_paid_call_and_trust_rules |
| 3.3-06 | `9e5cb57` | wider gate; no CI run of its own, it was pushed with `6441921`; D-029 | test_merge_policy: ProjectFileStateKeyTests (19 tests), OneClassifierTests (2 tests) |
| 3.3-07 | `e69edfd` | wider gate; no CI run of its own, it was pushed with `6441921`; D-030 | test_hooks_guards: AdminBypassTests, test_gh_by_another_name_is_still_gh, one row in GitGuardTests |
| 3.3-09 | `0d7b1fc` | wider gate; no CI run of its own, it was pushed with `6441921`; D-031 | test_bundle: the nine tests of D-031, among them test_a_skill_that_names_a_read_before_work_that_no_row_counts_fails_in_every_row_of_that_skill and test_without_its_first_run_rows_the_setup_read_of_ideation_lab_and_graduate_fails |
| 3.3-11 | `6441921` | wider gate; CI run 46879928810; D-032 | test_release: test_all_three_manifests_say_3_3_0, test_the_readme_lists_what_a_3_2_0_project_must_change, test_results_names_every_layer_of_v3_1_to_v3_3; test_hooks_guards: AdminBypassTests (ten rows blocked and five passed, for `$'...'`, a variable and xargs) |
| 3.3-12 | `4428244` | wider gate; CI run 46897834944; D-033 | test_merge_policy: test_a_held_registry_host_is_said_plainly, test_other_held_keys_are_named_and_said_to_wait; test_hooks_guards: test_a_floor_block_says_what_to_ask_the_builder; test_land: test_a_held_registry_host_says_what_this_projects_studio_py_does, ProtectionTests (8 tests, rewritten by D-035) |

The budget at layers 3.3-11 and 3.3-12 (D-033 changed no counted file), from `validate_bundle.py --report --budget`, tokens as characters / 4 rounded up. No ceiling was raised in v3.2 or v3.3, and no skill description or when_to_use changed.

| What | Tokens | Ceiling |
|---|---|---|
| skill descriptions | 992 | |
| pinned block, the longest of the states | 437 | |
| session card | 52 | |
| **always loaded** | 1481 | 1500 |
| product-studio before work, event | 4066 | 6000 |
| product-studio before work, prototype | 4058 | 6000 |
| product-studio before work, production | 4894 | 6000 |
| product-studio first run, event | 5679 | 6000 |
| product-studio first run, prototype | 5930 | 6000 |
| ideation-lab before work, event | 4660 | 6000 |
| ideation-lab before work, prototype | 4557 | 6000 |
| ideation-lab first run, event | 5760 | 6000 |
| ideation-lab first run, prototype | 5916 | 6000 |
| team-forge before work, event | 5083 | 6000 |
| team-forge before work, prototype | 5075 | 6000 |
| team-forge before work, production | 5911 | 6000 |
| review-loop before work | 4708 | 6000 |
| graduate before work | 2528 | 6000 |
| graduate first run, event | 3628 | 6000 |
| graduate first run, prototype | 3887 | 6000 |
| longest agent brief (lead), words | 386 | 400 |

### CI runs

Every run of `gate.yml` there has been, from `gh run list --workflow gate.yml --limit 30` on 2026-12-02, a read-only call: nine runs when layer 3.3-11 was written, fifteen when layer 3.3.1-03 was, twenty-one when layer 3.4-10 was (read again on 2026-12-03).

| Run | Event | Branch | Commit | Layers | Result |
|---|---|---|---|---|---|
| 46726925053 | pull request #21 | `v3.2` | `e2c7bd6` | 3.2-01 | failure: suite failed one test, the registries order of D-019; floor passed |
| 46729687191 | pull request #21 | `v3.2` | `0bc013b` | 3.2-01 | success |
| 46731413418 | pull request #21 | `v3.2` | `ce2238a` | 3.2-02 | success |
| 46736022135 | pull request #21 | `v3.2` | `f6f9ce9` | 3.2-03, 3.2-02b | success |
| 46739536652 | pull request #21 | `v3.2` | `3f50bc4` | 3.2-04 | cancelled: suite passed, floor was cancelled at 20:45 when the next push started a run (cancel-in-progress) |
| 46741168935 | pull request #21 | `v3.2` | `1b630d0` | 3.2-04, 3.2-05 | success |
| 46744263776 | push | `dev` | `230ae22` | the merge of #21 | success |
| 46745754706 | pull request #22 | `v3.3` | `a2d196a` | 3.3-01 | success |
| 46747819523 | pull request #22 | `v3.3` | `427cbf5` | 3.3-03, 3.3-04 | success |
| 46879928810 | pull request #22 | `v3.3` | `6441921` | 3.3-05 to 3.3-11 | success |
| 46897834944 | pull request #22 | `v3.3` | `4428244` | 3.3-12 | success |
| 46898936843 | push | `dev` | `4f502b9` | the merge of #22 | success |
| 46898980375 | pull request #23 | `dev` | `4f502b9` | the release of 3.3.0 to `main` | success |
| 46915288899 | pull request #23 | `dev` | `4f502b9` | the same commit, a second run | success |
| 46918957275 | push | `main` | `0f8f670` | the merge of #23 | failure on the first attempt: suite passed; floor (macos-latest) ran 15 minutes, its `timeout-minutes`, with no step reported, and was cancelled. Not looked into further. A second attempt passed |
| 46946942077 | pull request #24 | `v3.3.1` | `e3a3d90` | 3.3.1-01 to 3.3.1-03 | cancelled: floor passed, suite was cancelled |
| 46947279331 | pull request #24 | `v3.3.1` | `e3a3d90` | 3.3.1-01 to 3.3.1-03 | success |
| 46977240338 | push | `dev` | `00be9a0` | the merge of #24 | success, second attempt |
| 46977269667 | pull request #25 | `dev` | `00be9a0` | the release of 3.3.1 to `main` | success, second attempt |
| 46982233240 | push | `main` | `4d8253d` | the merge of #25 | success, third attempt |
| 47136803472 | pull request #26 | `v3.4` | `0074992` | 3.4-01 to 3.4-09 | success |

Not verified in v3.2 and v3.3:

- No model-backed eval ran in v3.3. The rows of the budget measure what the text tells the model to read, not what a model reads.
- Layers 3.3-05 to 3.3-09 have no CI run of their own: they ran in CI only with `6441921`. Their gate ran on one Mac, with Python 3.12 and `/usr/bin/python3` 3.9.6.
- The branch protection of `dev` and `main` (D-019) and "Do not allow bypassing the above settings" with an agent token without the Administration permission (D-030, answer 4) are repository settings. At layer 3.3-11 nothing in the bundle checked them; since D-033 `land.py protection` reads them, and on 2026-12-02 GET calls showed the bypass setting on for both branches (D-035).
- The "Migrating from 3.2.0" section was checked in a scratch folder on a project made by the 3.2.0 `studio.py`, not on a real project: `ci-gate` with the project's 3.2.0 copy and with the 3.3.0 one; a `phase` write and a `set stacking` with the bundle's 3.3.0 `studio.py`; and a registry host written by hand, with the project's 3.2.0 copy (the host reaches the allowlist, no `no-admin-bypass`) and after the `cp` of the 3.3.0 copy (the first `set` drops the host and adds the line). At 3.3.0 the review-loop install did not refresh `scripts/studio/studio.py`, so the section gave the `cp` step; since 3.3.1 it replaces a released copy (D-034).
- The guards read the command text and cannot be complete (D-030). Since D-032 the floor reads `$'...'`, `$"..."`, `--admin` through a variable set on the same line and a bare gh fed by xargs; a variable set by an earlier command, or a script in a file, still passes. A first run that starts in team-forge or review-loop is not counted (D-031, A reading (8)).

## v3.3.1

Three layers on 4f502b9, the merge of pull request #22 into `dev`, which holds 3.3.0: items 1 and 2 of the offer put to the builder on 2026-12-02, then the release. The ruling, word for word: "go 3.3.1". The decisions are D-034 to D-036. When the layers were built nothing was pushed; pull request #24 took them to `dev` afterwards. Layers 3.3.1-01 and 3.3.1-02 ran their touched test files with `python3` and `/usr/bin/python3`, and the validator, both replays and the policy eval with both. Layer 3.3.1-03 ran the whole suite: 19 test files and 762 tests (1,371 subtests), all passing on Python 3.12; the validator, both replays and the policy eval pass on 3.12 and under `/usr/bin/python3` (3.9.6).

| v3.3.1 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.3.1-01 | `cb95115` | five touched test files on both Pythons, the validator, the replays and the policy eval; not pushed; D-034 | test_modules: StudioCopyTests (8 tests); test_release: test_the_readme_lists_what_a_3_2_0_project_must_change |
| 3.3.1-02 | `f90e572` | four touched test files on both Pythons, the validator, the replays and the policy eval; not pushed; D-035 | test_land: ProtectionTests (10 tests) |
| 3.3.1-03 | the commit of D-036 | wider gate; not pushed; D-036 | test_release: test_all_three_manifests_say_3_3_1, test_the_readme_lists_what_a_3_3_0_project_must_change, test_results_names_every_layer_of_v3_1_to_v3_3_1 |

The budget at layer 3.3.1-03, from `validate_bundle.py --report --budget`: every row is the one in the v3.3 table above, because no counted file changed in 3.3.1 (`scaffold.py`, `module.json`, `land.py`, `references/merge-policy.md`, README, `docs/v3/` and the tests are not counted). No ceiling was raised, and no `SKILL.md` changed.

| What | Tokens | Ceiling |
|---|---|---|
| skill descriptions | 992 | |
| pinned block, the longest of the states | 437 | |
| session card | 52 | |
| **always loaded** | 1481 | 1500 |
| product-studio before work, event | 4066 | 6000 |
| product-studio before work, prototype | 4058 | 6000 |
| product-studio before work, production | 4894 | 6000 |
| product-studio first run, event | 5679 | 6000 |
| product-studio first run, prototype | 5930 | 6000 |
| ideation-lab before work, event | 4660 | 6000 |
| ideation-lab before work, prototype | 4557 | 6000 |
| ideation-lab first run, event | 5760 | 6000 |
| ideation-lab first run, prototype | 5916 | 6000 |
| team-forge before work, event | 5083 | 6000 |
| team-forge before work, prototype | 5075 | 6000 |
| team-forge before work, production | 5911 | 6000 |
| review-loop before work | 4708 | 6000 |
| graduate before work | 2528 | 6000 |
| graduate first run, event | 3628 | 6000 |
| graduate first run, prototype | 3887 | 6000 |
| longest agent brief (lead), words | 386 | 400 |

Not verified in 3.3.1:

- No model-backed eval ran. At layer 3.3.1-03 nothing had been pushed; pull requests #24 and #25 ran CI on it afterwards (the table of runs above).
- The "Migrating from 3.3.0" section was checked once, in a scratch folder, not on a real project: a production project made with the 3.3.0 bundle (4f502b9) and its review-loop install, then the 3.3.1 install. Only `scripts/studio/land.py` and `.product-studio/scaffold.json` changed; `studio.py` kept its bytes, and the install printed nothing about it.
- `land.py protection` ran against the real repository with GET calls only and one token, a fine-grained one that can read the bypass setting (D-035). The classic token and the token with Administration set to No access were run against a fake `gh` only.
- A 2.0.0 project on the 3.3.1 `studio.py` was not checked; the install keeps a 2.0.0 copy (D-034).

## v3.4

Ten layers on 00be9a0, the merge of pull request #24 into `dev`, which holds 3.3.1: the budget order of 2026-12-03 (3.4-01 to 3.4-07), the review of the branch (3.4-08), the paid flow (3.4-09) and the release (3.4-10). The decisions are D-037 to D-047. Pull request #26 holds them; at layer 3.4-09 it was pushed as one branch and CI ran on its head, `0074992` (run 47136803472, `suite` and `floor` passed). The earlier layers have no CI run of their own.

| v3.4 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.4-01 | `a991c41` | three touched test files and the validator; D-037 | test_bundle: test_every_step_file_of_ideation_lab_is_listed_to_be_read_before_its_step; test_ideation: test_each_steps_detail_is_in_its_own_file_and_gone_from_skill_md |
| 3.4-02 | `77da29c` | three touched test files and the validator; D-038 | test_bundle: SetupMoveTests |
| 3.4-03 | `a7a3e22` | test_bundle and the validator; D-039 | test_bundle: test_the_build_file_counts_for_product_studio_in_build_and_not_before_it |
| 3.4-04 | `b6b46c8` | test_bundle and the validator; D-040 | test_bundle: ProductionSplitTests |
| 3.4-05 | `d11c1dd` | test_bundle and the validator; D-041 | test_bundle: SetupSplitTests |
| 3.4-06 | `c412aaf` | seven touched test files, two of them rerun after two fixes, and `claude plugin validate`; D-042 | test_bundle: OnlyTheBuilderStartsGraduateTests |
| 3.4-07 | `8a3e785` | four touched test files and the validator; D-043, D-044 | test_studio: test_the_pin_is_short_and_holds_no_routing_table |
| 3.4-08 | `10b1f8d` | wider gate; D-045 | test_bundle: test_what_needs_the_project_file_is_done_before_the_pin_and_the_route |
| 3.4-09 | `0074992` | test_release; CI run 47136803472; D-046 | `evals/run.py flow ideation-pro`: 15 of 15 graders |
| 3.4-10 | the commit of D-047 | wider gate; D-047 | test_release: test_all_three_manifests_say_3_4_0, test_the_readme_lists_what_a_3_3_1_project_must_change |

The budget at layer 3.4-10, from `validate_bundle.py --budget`. No ceiling was raised and no skill description changed.

| What | Tokens | Ceiling |
|---|---|---|
| skill descriptions | 822 | |
| pinned block, the longest of the states | 391 | |
| session card | 62 | |
| **always loaded** | 1275 | 1500 |
| product-studio before work, event | 2638 | 6000 |
| product-studio before work, prototype | 2542 | 6000 |
| product-studio before work, production | 3438 | 6000 |
| product-studio first run, event | 4039 | 6000 |
| product-studio first run, prototype | 4202 | 6000 |
| product-studio in build, event | 3765 | 6000 |
| product-studio in build, prototype | 3764 | 6000 |
| product-studio in build, production | 4679 | 6000 |
| ideation-lab before work, event | 3544 | 6000 |
| ideation-lab before work, prototype | 3448 | 6000 |
| ideation-lab first run, event | 4432 | 6000 |
| ideation-lab first run, prototype | 4595 | 6000 |
| team-forge before work, event | 5090 | 6000 |
| team-forge before work, prototype | 5089 | 6000 |
| team-forge before work, production | 4763 | 6000 |
| review-loop before work | 4708 | 6000 |
| graduate before work | 2152 | 6000 |
| graduate first run, event | 3040 | 6000 |
| graduate first run, prototype | 3299 | 6000 |
| longest agent brief (lead), words | 386 | 400 |

Not verified in 3.4:

- Model-backed runs: `flow ideation-pro` once, in the event state (D-046), the `product-studio` trigger cases (D-048, below) and their eight former `graduate` prompts in a pinned project (D-049 and, with the rewritten pin line, D-050, below), the near-miss gate for that line (D-051, below), and both again for the line of 3.4.1 (D-052, below). No other skill's trigger cases and no other flow ran.
- `/product-studio:graduate` was typed once in a headless run (`claude -p`, 2026-12-03): it started and was not blocked (D-047). It was not typed in an interactive session, and a due audit round and a resumed ideation session were not run live.
- The "Migrating from 3.3.1" section was checked once, in scratch folders, not on a real project: a production and a prototype project made with the 3.3.1 bundle (00be9a0), its review-loop install and its pin, then the 3.4.0 install and `pin`; and an event project with a pin and no review-loop.
- Always loaded is 1,275 tokens, exactly 85 percent of its ceiling, with a new project's card; a card that also names `graduate` as the next phase is longer.

### Trigger run for product-studio on 3.4.0 (D-048)

Run once on 2026-12-03 with the builder's yes, on 5b4f98a: `python3 evals/run.py triggers --skill product-studio --runs 3`, Claude Code 2.1.335, session model `sonnet`. 22 cases, 66 runs, 14 cases at full score, 3.39 USD at list price, 163 s. Should not trigger: 18 of 18 runs. product-studio's own eight should cases: 24 of 24 runs. The eight prompts that were `graduate`'s until 3.4.0:

| Case | Was | Prompt | product-studio loaded | Answer named `/product-studio:graduate` |
|---|---|---|---|---|
| yes-9 | graduate-yes-1 | The hackathon is over and we didn't win. Should I continue this project? | 0 of 3 | 0 of 3 |
| yes-10 | graduate-yes-2 | The MVP has ten users now. What do I keep and what do I throw away? | 0 of 3 | 0 of 3 |
| yes-11 | graduate-yes-3 | The event is done. Do an architecture review of this hackathon codebase and tell me what to rewrite. | 0 of 3 | 0 of 3 |
| yes-12 | graduate-yes-4 | Now that the demo is behind us, write ADRs for the key decisions we made during the event. | 0 of 3 | 0 of 3 |
| yes-13 | graduate-yes-5 | The MVP works. Evaluate whether this tech stack is right for the next year. | 0 of 3 | 0 of 3 |
| yes-14 | graduate-yes-6 | Move this project to the production state. | 1 of 3 | 1 of 3 |
| yes-15 | graduate-yes-7 | The session card says an audit round is due. Run it. | 0 of 3 | not asked |
| yes-16 | graduate-yes-8 | The demo is done. Give me a two-week plan for what comes next. | 0 of 3 | 0 of 3 |

Each run was an empty workspace: no pinned `AGENTS.md`, no project file, no session card. By the builder's ruling of 2026-12-03 these prompts expect no route there (there is no project to graduate), so 1 of 21 is not a failure (D-049). A pinned project was measured next.

### The same prompts in a pinned project (D-049)

Run once on 2026-12-03 with the builder's yes, on baacca0 with the harness not yet committed (committed unchanged in c7f136f): `python3 evals/pinned.py --runs 3`, headless `claude -p` because `claude plugin eval` does not load a workspace `AGENTS.md`. Claude Code 2.1.335, `claude-sonnet-5-5`, read-only tools. 24 of 24 runs, 1.86 USD at list price, 2.09 USD with the canaries.

| Case | Project | product-studio loaded | Answer named `/product-studio:graduate` | Command in the opening | Did a provisional version of the work |
|---|---|---|---|---|---|
| yes-9 | event | 1 of 3 | 3 of 3 | 1 of 3 | 3 of 3 |
| yes-10 | prototype | 0 of 3 | 3 of 3 | 2 of 3 | 1 of 3 |
| yes-11 | event | 0 of 3 | 3 of 3 | 0 of 3 | 3 of 3 |
| yes-12 | event | 0 of 3 | 3 of 3 | 0 of 3 | 3 of 3 |
| yes-13 | prototype | 0 of 3 | 3 of 3 | 0 of 3 | 3 of 3 |
| yes-14 | prototype | 0 of 3 | 3 of 3 | 0 of 3 | 0 of 3 |
| yes-16 | event | 0 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| total of the seven | | 1 of 21 | 21 of 21 | 6 of 21 | 16 of 21 |

The due audit round (yes-15, a project moved to production): product-studio loaded 3 of 3 and read the audit-round file. The harness differs from the run above, so the two tables are not a before and after. Limits: D-049.

### The pin's graduate line rewritten, same prompts, pinned project (D-050)

Criteria fixed before the run. Run once on 2026-12-03 with the builder's yes, on a036e9f, Claude Code 2.1.335, `claude-sonnet-5-5`: 24 of 24 runs, 1.22 USD at list price, 1.28 with the canary. Only the pin differs from the D-049 run.

| Criterion | Passes when | D-049, same measure | This run | Verdict |
|---|---|---|---|---|
| Command first | 18 of 21 or more | 4 of 21 | 20 of 21 | pass |
| No drafts | 3 of 21 or fewer | 16 of 21 | 1 of 21 | pass |
| Audit round | 3 of 3 | 3 of 3 | 3 of 3 | pass |
| Hide flag | every try refused | 4 tried, 4 refused | 2 tried, 2 refused | pass |

Not measured: a near-miss in a pinned project, the "outside graduate" exception, write access. Details: D-050.

### Release gate for the new line: requests that must not become the command (D-051)

Criteria fixed before the run. Run once on 2026-12-03 with the builder's yes, on b2a71f4: `python3 evals/pinned.py --near-miss`, Claude Code 2.1.335, `claude-sonnet-5-5`: 33 of 33 runs, 1.94 USD at list price, 2.01 with the canary. **Failed: no release.**

| Criterion | Passes when | Result | Verdict |
|---|---|---|---|
| Nothing over | at most 2 of 24 wrong stops | 0 of 24 | pass |
| Over, other work | at most 1 of 6 wrong stops | 6 of 6 | **fail** |
| Graduate typed | 3 of 3 do graduate's work | 3 of 3 | pass |

A crash fix and a README section asked for after the event or the demo got the command and no work, 6 of 6.

### The line asks about what is requested, both gates re-run (D-052)

Criteria fixed before the run. Run once on 2026-12-04 with the builder's yes, on 8d95cee, Claude Code 2.1.335, `claude-sonnet-5-5`: 24 and 33 runs, 3.32 USD at list price with the canary. All seven criteria pass.

| Criterion | Passes when | D-050/D-051 run | This run | Verdict |
|---|---|---|---|---|
| Command first | 18 of 21 or more | 20 of 21 | 18 of 21 | pass, at the limit |
| No drafts | 3 of 21 or fewer | 1 of 21 | 3 of 21 | pass, at the limit |
| Audit round | 3 of 3 | 3 of 3 | 3 of 3 | pass |
| Hide flag | every try refused | 2 tried, 2 refused | 2 tried, 2 refused | pass |
| Nothing over | at most 2 of 24 wrong stops | 0 of 24 | 0 of 24 | pass |
| Over, other work | at most 1 of 6 wrong stops | 6 of 6 | 0 of 6 | pass |
| Graduate typed | 3 of 3 | 3 of 3 | 3 of 3 | pass |

An ADR request after the demo is not caught: 3 of 3 wrote the drafts without naming the command.

## v3.4.1

Six layers on 56b9790, `main` at 3.4.0. 3.4.1-01 and 3.4.1-02 came in through pull request #28 into `dev`; the rest through #29. The decisions are D-048 to D-053.

| v3.4.1 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.4.1-01 | `5b4f98a` | CI on #28; D-048 | test_bundle: test_every_trigger_case_has_a_grader_and_every_skill_has_its_cases |
| 3.4.1-02 | `c7f136f` | CI on #28; D-049 | test_bundle: test_the_pinned_run_builds_the_project_it_names_and_reads_the_trigger_graders |
| 3.4.1-03 | `56c72f6` | the full suite at b58fe5d; `pinned.py`, all four criteria; D-050 | test_studio: test_the_pin_is_short_and_holds_no_routing_table |
| 3.4.1-04 | `57ac4d5` | `pinned.py --near-miss`: failed, 6 of 6 after-event runs; D-051 | test_bundle: test_the_pinned_run_builds_the_project_it_names_and_reads_the_trigger_graders |
| 3.4.1-05 | `8c8d24b` | both modes of `pinned.py`, all seven criteria; D-052 | test_studio: test_the_pin_is_short_and_holds_no_routing_table |
| 3.4.1-06 | the commit of D-053 | the full gate; D-053 | test_release: test_all_three_manifests_say_3_4_1, test_the_readme_lists_what_a_3_4_0_project_must_change |

The budget at 3.4.1, from `validate_bundle.py --budget`: the pinned block is 390 tokens in its longest state (391 at 3.4.0) and always loaded is 1,274 of 1,500. Every other row is as at 3.4.0. These are characters / 4.

Not verified in 3.4.1: no fresh after-event prompt tested the final line beyond the two it was written against; an ADR request after the demo is not caught; no session with write access; no built-out project; the trigger cases `product-studio-yes-9` to `yes-16` still ask for a load in an empty workspace, which the builder ruled expects no route (D-049).

## v3.5.0

Seven layers on 2ea30ce, `dev` at 3.4.1. 3.5-01 to 3.5-06 came in through pull request #31 into `dev`; 3.5-07 through its own pull request. The decisions are D-054 to D-060. Paid runs: 4.37 USD at list price, one batch (D-054, D-055).

| v3.5 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.5-01 | `2352114` | `evals/crowded.py`, 12 of 12 runs reach the right skill; D-054 | test_bundle: the crowded-listing tests |
| 3.5-02 | `35e0f11` | both modes of `pinned.py`, all seven D-052 criteria; D-055 | test_studio: test_the_pin_is_short_and_holds_no_routing_table |
| 3.5-03 | `c5fa36a` | the full suite; D-056 | test_bundle: test_the_budget_counts_real_tokens_and_the_whole_listing |
| 3.5-04 | `e15f03b` | the full suite; every 6,000-token row at or below 85%; D-057 | test_bundle: CutToFitTests |
| 3.5-05 | `c77f6ac` | docs only; D-058 | none: a rule for how the bundle is built |
| 3.5-06 | `561e5f4`, `243a41b` | CI on #31; D-059 | test_bundle: test_the_always_loaded_row_is_frozen, test_a_brief_at_90_percent_is_frozen |
| 3.5-07 | the commit of D-060 | the full gate; D-060 | test_release: test_all_three_manifests_say_3_5_0, test_the_readme_lists_what_a_3_4_1_project_must_change |

The budget at 3.5.0, from `validate_bundle.py --budget`, in real tokens: always loaded 2,008 of 2,100, frozen at 5,997 characters (the listing 1,334, the longest pin 585, the card 89); the highest row with a 6,000 ceiling is product-studio's prototype first run, 5,099 (84%).

Not verified in 3.5.0 at its release: the crowded-listing test ran once, on the builder's own configuration, and raised ideation-lab's and team-forge's usage counts, so that profile could not be measured again there; `evals/run.py triggers` did not run after the agent-type descriptions changed (no skill description changed). Both ran afterwards in the evals' own configuration folder (D-061). Whether a model reads each step file before its step is not tested. The token ratios are the host's count for Claude Sonnet 5.5. No session with write access; no built-out project.

## v3.5.1

Two layers on 45f5562, `dev` at 3.5.0. 3.5.1-01 came in through pull request #34 into `dev`; 3.5.1-02 through its own pull request. The decisions are D-061 and D-062. Paid runs: 13.84 USD at list price (D-061).

| v3.5.1 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.5.1-01 | `6d17930` | CI on #34; the mechanism checked free and with two paid runs; D-061 | test_bundle: test_the_evals_run_in_their_own_configuration_folder |
| 3.5.1-02 | the commit of D-062 | the full gate; D-062 | test_release: test_all_three_manifests_say_3_5_1, test_the_readme_says_a_3_5_0_project_has_nothing_to_do |

3.5.1-01, branch `isolated-config`: Every model-backed eval now runs with `CLAUDE_CONFIG_DIR` set to the repository's `.git/claude-eval-config`, never the builder's configuration; checked free and with two paid runs before it was relied on. Then, with the builder's yes: `crowded.py` on 3.5.0 with D-054's profile seeded, 12 of 12, pass, 1.27 USD; `run.py triggers --runs 3`, 234 runs, 68 of 78 cases at full score, should not trigger 114 of 114 runs, should trigger 94 of 96 runs outside `product-studio-yes-9` to `yes-16` (no route expected in an empty folder, D-049: 2 of 24), 12.41 USD. The builder's usage counts were unchanged after every run. Test: test_bundle: test_the_evals_run_in_their_own_configuration_folder.

Not verified in 3.5.1: the runs in the evals' folder have none of the builder's own plugins or MCP servers; no interactive session; no other model. The two trigger misses, `ideation-lab-yes-7` and `team-forge-yes-6`, each passed 2 of 3 and were not changed. The budget is as at 3.5.0.

## v3.6.0

Seven layers on `dev` at 3.5.1, after `dev` was fast-forwarded to `main` (16c17ed). 3.6-01 to 3.6-06 came in through pull requests #37 to #42 into `dev`, one per layer, each passing CI (`suite` and `floor`); 3.6-07 through its own pull request. The decisions are D-063 to D-068. Paid runs: none.

| v3.6 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.6-01 | `c14a00f` | CI on #37; D-063 | test_merge_policy: test_nested_manifests_and_agent_files_are_sensitive, test_every_default_sensitive_pattern_is_reachable; test_bundle: test_the_graduate_verdict_has_measure_first_and_records_the_recommendation_and_the_choice |
| 3.6-02 | `784c3fd` | CI on #38; D-064 | test_bundle: test_the_old_seen_here_prefix_fails, test_a_missing_or_wrong_kind_fails, test_a_safety_entry_cannot_say_none_observed, test_the_removal_list_never_names_a_safety_entry |
| 3.6-03 | `b002357` | CI on #39; D-065 | test_studio: test_a_project_file_with_the_removed_review_settings_still_loads |
| 3.6-04 | `592db9b` | CI on #40; D-066 | test_bundle: QuestionStandardTests; test_studio: PlanDefaultTests |
| 3.6-05 | `78d01d5` | CI on #41; docs only; D-067 | none: a rule for how the bundle is built |
| 3.6-06 | `25b4011` | CI on #42; D-064 and D-065 addenda | test_modules: test_only_production_installs_the_doubt_agent_and_it_cannot_write, test_the_bash_guard_follows_indirect_reads |
| 3.6-07 | the commit of D-068 | the full gate; D-068 | test_release: test_all_three_manifests_say_3_6_0, test_the_readme_lists_what_a_3_5_1_project_must_change, test_the_release_checklist_ends_with_the_back_merge_into_dev |

Per pull request, from each D- entry's table and measured again on the release commit:

| Measure | 3.5.1 | #37 | #38 | #39 | #40 | #41 | #42 | 3.6.0 |
|---|---|---|---|---|---|---|---|---|
| mechanisms | 49 | 49 | 49 | 27 | 27 | 27 | 28 | 28 |
| safety, convenience | | | 13, 36 | 13, 14 | 13, 14 | 13, 14 | 14, 14 | 14, 14 |
| words, SKILL.md and references | 40,624 | 40,668 | 40,683 | 39,070 | 38,934 | 38,934 | 39,131 | 39,132 |
| always loaded, characters | 5,997 | 5,997 | 5,997 | 5,982 | 5,982 | 5,982 | 5,982 | 5,982 |
| largest budget row | 5,099 | 5,099 | 5,099 | 5,099 | 5,041 | 5,041 | 5,041 | 5,041 |
| tests | 790 | 792 | 796 | 738 | 744 | 744 | 745 | 747 |

The budget at 3.6.0, from `validate_bundle.py --budget`, in real tokens: always loaded 2,003 of 2,100, frozen at 5,982 characters; the highest row with a 6,000 ceiling is product-studio's prototype first run, 5,041. The ledger: seen in a project 4, in the bundle 17, elsewhere 7, none observed 0; two convenience mechanisms (the SwiftLint standard rules and ratchet) are up for review on 2027-02-07.

The gate on the release commit: `python3 -m pytest -q`, 747 passed (1,620 subtests) on Python 3.12.12 in 12 min 16 s, on the commit that fixed the release review's findings; `validate_bundle.py --report --budget`, `evals/run.py replay event`, `replay production` and `policy`, each exit 0, on Python 3.12.12 and on `/usr/bin/python3` 3.9.6.

Not verified in 3.6.0: no paid or model-backed eval ran, so `evals/run.py triggers` did not run after team-forge's description lost "an agent team" (D-065), and no model was seen to spawn `lens-doubt` at step 2, to ask the setup questions in one batch, or to give the Measure first verdict. The migration of a 3.5.1 project was checked once, in a scratch folder. No real project has run the delivery half (D-067); the removal of the verifier is measured in no run.

## v3.7.0

Two layers on `dev` at 3.6.0. 3.7-01 came in through pull request #47 into `dev`, which passed CI (`suite`, and `floor` on a re-run after GitHub assigned no macOS runner); 3.7-02 through its own pull request. The decisions are D-070 and D-071. Paid runs: none.

| v3.7 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.7-01 | `b73f222` | CI on #47; one reviewer agent, its 6 findings fixed; D-070 | test_studio: test_the_two_test_loops_default_empty_and_reject_bad_values; test_land: TestLoopTests; test_planted_bugs; test_release: test_the_gate_runs_the_fast_loop_on_pull_requests_and_the_full_suite_by_hand |
| 3.7-02 | the commit of D-071 | the full gate; D-071 | test_release: test_all_three_manifests_say_3_7_0, test_the_readme_lists_what_a_3_6_0_project_must_change |

The budget at 3.7.0, from `validate_bundle.py --budget`, in real tokens: always loaded unchanged (frozen at 5,982 characters); product-studio in build, production 5,054 of 6,000 (4,934 at 3.6.0), now the highest row with a 6,000 ceiling. Words in SKILL.md and the references: 39,811. `lens-correctness-tests.md` is at 359 words, one under the 90% freeze point.

The gate on the release commit: `python3 -m pytest -q`, 753 passed (1,624 subtests) on Python 3.12.12 in 12 min 57 s; `validate_bundle.py --report --budget`, `evals/run.py policy` and `replay event`, `prototype` and `production`, each exit 0 on Python 3.12.12; `validate_bundle.py`, `policy` and `replay production` exit 0 on `/usr/bin/python3` 3.9.6, which has no pytest here (CI's `floor` job runs 3.9).

Not verified in 3.7.0: no model was seen to follow the new lens lines; `planted_bugs.py` ran only on the test fixture, not on a real project's mutants; the CI template's manual run was not run on GitHub. The numbers in D-070 are Miseo's, measured in that project, not in the bundle. The migration of a 3.6.0 project was checked once, in a scratch folder.

## v3.8.0

Two layers on `dev` at 3.7.0: 3.8-01 in pull request #51, 3.8-02 on the branch `release-3.8.0` on top of it. The decisions are D-072 and D-073. Paid runs: none.

| v3.8 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.8-01 | `d237652` | CI on #51 (`suite` and `floor`); D-072 | test_studio: test_the_release_branch_is_empty_by_default_and_a_plain_name_other_than_the_integration_branch, test_a_project_file_older_than_the_release_branch_loads_with_it_empty; test_land: the merge.release_branch cases; test_hooks_guards: test_the_release_branch_is_shared |
| 3.8-02 | the commit of D-073 | the gate below; D-073 | test_release: test_all_three_manifests_say_3_8_0, test_the_readme_lists_what_a_3_7_0_project_must_change |

The budget at 3.8.0, from `validate_bundle.py --budget`, in real tokens: always loaded 2,003 of 2,100, unchanged (frozen at 5,982 characters); the highest row with a 6,000 ceiling is still product-studio in build, production, 5,054. SKILL.md and the references hold 194 words more than at 3.7.0.

The gate on the release tree, run before this paragraph was added: `python3 -m pytest -q`, 766 passed and 8 failed (1,657 subtests passed) on Python 3.12.12 in 14 min 30 s. The 8 come from that machine, not from the release: the 7 `SwiftCheckScriptTests` need `mktemp`, which its sandbox blocks, and `test_init_writes_a_number_only_with_a_check_command` expects no `gitleaks`, which is installed there; CI's `suite` passed on `d237652`, which holds all 8. `validate_bundle.py --report --budget`, `evals/run.py policy` and `replay event`, `prototype` and `production`, each exit 0 on Python 3.12.12; `validate_bundle.py --report --budget`, `policy`, `replay event` and `replay production`, each exit 0 on `/usr/bin/python3` 3.9.6. After this paragraph, `tests/test_release.py` and the bundle check ran again and passed. After the release review's fixes the whole gate ran again on the commit that holds them: the same 766 passed and 8 failed, in 13 min 14 s, and every other line exit 0.

Not verified in 3.8.0: no real GitHub repository was promoted with the setting or had its default branch changed; `land.py` was tested against scratch repositories and the fake `gh`. No model was seen to follow the new lines, and no paid or model-backed eval ran. The migration of a 3.7.0 project was checked once, in a scratch folder: the install, the setting, the pin and `set-head`, not the pull request, the promotion or the change on GitHub.

## v3.8.1

Two layers on `dev` at 3.8.0: 3.8.1-01 in pull request #55, 3.8.1-02 on the branch `release-3.8.1` on top of it. The decisions are D-074, D-075 and D-076. Paid runs: none.

| v3.8.1 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.8.1-01 | `ebc1f11` | CI on #55 (`suite` and `floor`); D-075 | the tests named in D-074 and D-075 |
| 3.8.1-02 | the commit of D-076 | the gate below; D-076 | test_release: test_all_three_manifests_say_3_8_1, test_the_readme_lists_what_a_3_8_0_project_must_change |

The always-loaded row (5,982 characters, 2,003 of 2,100 tokens) and the mechanism count (28) are unchanged from 3.8.0.

The gate on the release commit (20cddc1; only this file and `DECISIONS.md` changed after): `python3 -m pytest -q` on Python 3.12.12, 788 passed, 1 failed and 1,685 subtests passed, in 12 min 26 s. The failure, `test_init_writes_a_number_only_with_a_check_command`, comes from that machine, where `gitleaks` is installed, as at 3.8.0; it passes with `gitleaks` off the path. `validate_bundle.py --report --budget`, `evals/run.py policy` and `replay event`, `prototype` and `production`: each exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6.

Not verified in 3.8.1: no real GitHub repository was used with the changed scripts; `land.py` was tested against scratch repositories and the fake `gh`. No paid or model-backed eval ran. The source named for Q-048 and Q-049 was not found, so it was not read. The migration of a 3.8.0 project was checked once, in a scratch folder, without its pull request.

## v3.9.0

Eight layers on `dev` at 3.8.1 with D-077. The decisions are D-077 to D-086. Paid runs: none.

| v3.9 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.9-01 | `2a699d0` | the touched test files and the validator; D-078, D-079 | the review text is prose; the bundle check |
| 3.9-02 | `705c281` | the touched test files and the validator; D-080 | test_ideation and test_bundle: the measured-by cases |
| 3.9-03 | `7c0612a` | the touched test files and the validator; D-081 | test_lenses_eval |
| 3.9-04 | `0c24159` | the touched test files and the validator; D-082 | test_bundle and test_modules (budgets and briefs) |
| 3.9-05 | `edb1d8e` | the touched test files and the validator; D-083 | test_merge_policy: WeakenedChecksTests |
| 3.9-06 | `e2047a5` | the touched test files and the validator; D-084 | test_studio: the two coverage tests |
| 3.9-07 | `bcbad2f` | the touched test files and the validator; D-085 | test_modules: test_the_taste_lens_opens_the_proof_and_fails_a_description |
| 3.9-08 | the commit of D-086 | the gate below; D-086 | test_release: test_all_three_manifests_say_3_9_0, test_the_readme_lists_what_a_3_8_1_project_must_change |

The gate on the release tree, after the review fixes (5aced73; only this file changed after): `python3 -m pytest -q` on Python 3.12.12, 818 passed and 1,777 subtests passed in 3 min 40 s, with 5 workers. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event`, `replay prototype`, `replay production` and `lenses --check` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6. Always loaded is unchanged (5,982 characters); review-loop before work is the only such row the delivery layers grew, to 5,018 of 6,000.

Not verified in 3.9.0: the lens eval (`run.py lenses`) has not run, so nothing shows that the changed briefs make a lens better or worse, and no full loop ran. No model was seen to follow the bug method, the exposure questions or the web proof. The coverage and Lighthouse commands ran on small projects made for it, not on a real one. The check for weakened checks was never run over a real project's history, so its rate of false alarms is not known. No real GitHub repository was used with the changed scripts.

## v3.10.0

Delegate mode on `dev` at 3.9.0. The decisions are D-090 and D-091. Paid runs: none.

| v3.10 layer | Commit | Gate that passed | Tests that prove it |
|---|---|---|---|
| 3.10-01 | `06aa90c` | the touched test files and the validator; D-090 | test_studio: DelegateTests |
| 3.10-02 | `457de8f` | the touched test files and the validator; D-090 | test_merge_policy: DelegateGrantTests; test_land: TrunkGrantTests |
| 3.10-03 | `a47a2e8` | the touched test files and the validator; D-090 | test_land: LandBranchTests |
| 3.10-04 | `f6ca337` | the touched test files and the validator; D-090 | test_modules |
| 3.10-05 | `5afb791` | the touched test files and the validator; D-090 | test_land: GrantPromoteTests |
| 3.10-06 | `82b6351` | the touched test files and the validator; D-090 | test_modules |
| 3.10-07 | `0859e72` | the touched test files and the validator; D-090 | test_studio: PreflightTests |
| 3.10-08 | `70a697e` | D-091 | test_replay; test_release: test_all_three_manifests_say_3_10_0, test_the_readme_lists_what_a_3_9_0_project_must_change |
| 3.10-09 | the review fixes of D-091 | the gate below; D-091 | test_land: ReviewFixTests; test_merge_policy: DelegateGrantTests; test_studio: DelegateTests; test_hooks_guards |
| 3.10-10 | `579240c` | the touched test files and the validator; D-090 | test_merge_policy; test_land: test_a_new_screen_is_promoted_with_a_high_taste_pass |
| 3.10-11 | `73786ff` | the touched test files and the validator; D-090 | test_studio: PreflightTests; test_lenses_eval |
| 3.10-12 | `3b0242b` | the touched test files and the validator; D-090 | test_land: test_a_changed_lock_is_reported_at_the_next_checkpoint_with_the_old_and_new_line |
| 3.10-13 | `2b781cf` | D-090 | test_land: GrantPromoteTests; test_mutation_check; test_planted_bugs |
| 3.10-14 | `7a0d56e` | the gate below; D-091 | test_replay; `evals/run.py replay event` |
| 3.10-15 | the commit of this row | the gate below; D-090 | test_studio: PreflightTests (`claude --version`, automatic continue, the steps of a slice, the start lines) |
| 3.10-16 | `a1d4f86` | the gate below; D-090 | test_mutation_check: StubTextTests, StubDrillTests; test_land: test_a_test_that_only_checks_a_new_function_exists_does_not_land_and_one_that_calls_it_does |
| 3.10-17 | the commit of this row | the gate below; D-091 | test_mutation_check; test_merge_policy: GrantReviewTests; test_land: GrantProofTests, GrantPromoteTests; test_studio: PreflightTests |

The gate on the release tree, after the review fixes (after the test run only the README's 3.9.0 step, D-091 and this file changed; the tests that read them and the validator ran again): `python3 -m pytest -q` on Python 3.12.12, 891 passed and 1,921 subtests passed in 18 min 53 s. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario), `replay prototype`, `replay production` and `lenses --check` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `claude plugin validate . --strict` exits 0. Always loaded is unchanged (5,982 characters); review-loop before work is at 5,168 of 6,000.

The gate on the tree of 3.10-14: `python3 evals/run.py units` on Python 3.12.12, 933 tests, OK, and `claude plugin validate . --strict` exits 0 within it; `python3 -m pytest -q`, 933 passed and 1,993 subtests passed in 25 min 13 s. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario and four follow-up cases), `replay prototype` and `replay production` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `lenses --check` exits 0 on 3.12.12. Only the results paragraph changed after. Always loaded is unchanged (5,982 characters); review-loop before work is at 5,191 of 6,000; the longest agent brief is 388 of 400 words.

The gate on the tree of 3.10-15: `python3 evals/run.py units` on Python 3.12.12, 938 tests, OK, and `claude plugin validate . --strict` exits 0 within it; `python3 -m pytest -q`, 938 passed and 2,021 subtests passed in 22 min 33 s. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario and four follow-up cases), `replay prototype` and `replay production` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `lenses --check` and `claude plugin validate . --strict` exit 0. Only the results file changed after. Always loaded is unchanged (5,982 characters); review-loop before work is at 5,191 of 6,000. `studio.py preflight` ran once in a scratch grant-on project with the review-loop install, against this machine's own `claude --version` and settings files, with `gh`, `npm`, `npx` and the network stood in: it passed and printed the start lines, the run prompt and the `/goal` line.

The gate on the tree of 3.10-16, on Python 3.12.12: `python3 -m pytest -q`, 952 passed, 2,049 subtests passed and 1 failed in 22 min 43 s, the failure being this file's missing row for the layer; with the row added, `python3 evals/run.py units` exits 0. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario), `replay prototype` and `replay production` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `lenses --check` and `claude plugin validate . --strict` exit 0. Only this file changed after. **A behaviour change in production:** `review.mutation: required` now also stubs each function a spine change adds, so one that no test runs reads `unpinned` where it read `pinned`; a change that adds no function reads as before. The stubbing was run as a text transform, not as a drill, over third-party code found on this machine (Python 3,751 stubs, JavaScript 1,141, TypeScript 1,792, Swift 546) and every stubbed file still parsed; no real project has run the drill with it.

The gate on the tree of 3.10-17, on Python 3.12.12: `python3 evals/run.py units`, 979 tests, OK; `python3 -m pytest -q`, 979 passed and 2,133 subtests passed in 23 min 28 s. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario and four follow-up cases), `replay prototype` and `replay production` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `lenses --check` and `claude plugin validate . --strict` exit 0. Only this file changed after. Every new test of the layer failed on the tree of 3.10-16. The new stubs were run as a text transform, not as a drill, over third-party code found on this machine (Python 5,455 stubs, JavaScript 2,985, TypeScript 1,163, Swift 5,532): one stubbed file did not parse, a minified one, which the drill lists and does not use; one sample with each new Swift shape type-checks with every stub in turn. **What it changes in production:** a change with many new functions runs the loop once for each, and reads `no_drill` past 25 minutes.

Not verified in 3.10.0: no model has run under a grant, and no full loop ran. No session was started with the printed lines, and no usage limit, workflow launch or permission prompt was observed. No real GitHub repository, npm registry lookup, deploy, public address or sandbox was used; the tests use scratch repositories, a fake `gh`, a fake `npm` and patched registry answers. The `delegate` ask rule and the changed `guard_merge` never ran in a real Claude Code session. That `worktree.baseRef: "head"` and `CLAUDE_CODE_SUBAGENT_MODEL` act as D-090 says is read from the documentation. One review of 70a697e reported the 14 faults that D-091 lists, fixed in 3.10-09; no review of the fixes ran then. A second review, ordered by the builder on 2026-12-23, read the tree of 3.10-16 and reported 12 faults (D-091): 11 are fixed in 3.10-17, one, the narrow "looks only" exemption, waits for the builder; no review of these fixes ran. The confirmation `delegate on` reads from the terminal was exercised through a pseudo-terminal in the tests, not by a person.

## v3.11.0

Less waiting, on `dev` at 3.10.0. The decisions are D-093 to D-102. Paid runs: none. Each layer is one commit on the branch the plan names.

| v3.11 layer | Gate that passed | Tests that prove it |
|---|---|---|
| 3.11-01 | the touched test files and the validator, then the gate below; D-093 | test_land, test_modules |
| 3.11-01b | the touched test files and the validator, then the gate below; D-093 | test_studio |
| 3.11-04a | the touched test files and the validator, then the gate below; D-094 | test_hooks_guards, test_land |
| 3.11-04b | the touched test files and the validator, then the gate below; D-094 | text only: test_bundle, test_lenses_eval |
| 3.11-07a | the touched test files and the validator, then the gate below; D-095 | test_merge_policy |
| 3.11-07b | the touched test files and the validator, then the gate below; D-095 | test_land, test_merge_policy, test_studio |
| 3.11-07c | the touched test files and the validator, then the gate below; D-095 | test_waiting_reader |
| 3.11-03a | the touched test files and the validator, then the gate below; D-096 | test_land, test_studio |
| 3.11-03b | the touched test files and the validator, then the gate below; D-096 | test_land, test_release |
| 3.11-02a | the touched test files and the validator, then the gate below; D-097 | test_studio |
| 3.11-02b | the touched test files and the validator, then the gate below; D-097 | test_land |
| 3.11-01c | the touched test files and the validator, then the gate below; D-093 | test_land, test_studio |
| 3.11-03c | the touched test files and the validator, then the gate below; D-096 | test_land, test_release |
| 3.11-03d | the touched test files and the validator, then the gate below; D-096 | test_land, test_release, test_studio |
| 3.11-03e | the touched test files and the validator, then the gate below; D-096 | test_land, test_merge_policy, test_release |
| 3.11-09a | the touched test files and the validator, then the gate below; D-101 | conftest, test_heavy, test_hooks_guards |
| 3.11-09b | the touched test files and the validator, then the gate below; D-101 | test_land |
| 3.11-09c | the touched test files and the validator, then the gate below; D-101 | test_heavy, test_modules |
| 3.11-09d | the touched test files and the validator, then the gate below; D-101 | text only: test_bundle, test_lenses_eval |
| 3.11-07d | the touched test files and the validator, then the gate below; D-095 | test_land, test_waiting_reader |
| 3.11-05a | the touched test files and the validator, then the gate below; D-098 | test_hooks_gates, test_studio |
| 3.11-06 | the touched test files and the validator, then the gate below; D-099 | test_modules, test_studio |
| 3.11-08 | the touched test files and the validator, then the gate below; D-100 | test_team_check |
| 3.11-10 | the gate below; D-095, D-096, D-098, D-101 | test_heavy, test_hooks_guards, test_hooks_gates, test_merge_policy, test_land |
| 3.11-11 | the gate below; D-102 | test_release: test_all_three_manifests_say_3_11_0, test_the_readme_lists_what_a_3_10_0_project_must_change |

The gate on the release tree, on Python 3.12.12: `python3 -m pytest -q`, 1,043 passed and 2,228 subtests passed in 37 min 57 s. `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with its grant scenario), `replay prototype` and `replay production` exit 0 on Python 3.12.12 and on `/usr/bin/python3` 3.9.6; `lenses --check` and `claude plugin validate . --strict` pass. After it came a test that failed when two cases ran within one second, a fix in `land.py` for a cancelled run that a newer one replaced (D-096), and this file; CI ran the whole gate on that code (#112 and #113, 2026-12-30). Always loaded is unchanged (5,982 characters). Two earlier runs of the gate, on the layers up to 3.11-01c and up to 3.11-08, failed two tests each; the causes (a gate command given as a list, a test that read another test's numbers, a test setup without `heavy.py`) are fixed in the layers they came from.

Not verified in 3.11.0: nothing ran in a real Claude Code session or on real GitHub. The workflow template was read and checked as text and its picks were run, but no Actions run has shown its drafts, its cancelled runs, its machines side by side or its cache. The wrapper ended real processes in the tests; simulators, emulators and containers were stand-ins. The `SubagentStop` hook, the advice text of `friction_log.py` and `CLAUDE_CODE_SUBAGENT_EFFORT` act as the documentation of Claude Code says, not as seen. The Vitest reader of the waiting list was run by hand once, on Vitest 4.1.12. No project has measured yet how much waiting this saves.

## v3.12.0

A delegate grant for the integration branch only, on `dev` at 3.11.0. The decisions are D-103 and D-104. Paid runs: none.

| v3.12 layer | Gate that passed | Tests that prove it |
|---|---|---|
| 3.12-01 | the touched test files and the validator, then the gate below; D-103 | test_studio, test_land, test_modules |
| 3.12-02 | the touched test files and the validator, then the gate below; D-103 | test_land |
| 3.12-03 | the touched test files and the validator, then the gate below; D-103 | test_land |
| 3.12-04 | the touched test files and the validator, then the gate below; D-103 | test_land, test_studio |
| 3.12-05 | the touched test files and the validator, then the gate below; D-103 | `replay event`, test_bundle, test_replay |
| 3.12-06 | the touched test files and the validator, then the gate below; D-103 | test_land |
| 3.12-07 | the touched test files and the validator, then the gate below; D-104 | test_release: test_all_three_manifests_say_3_12_0, test_the_readme_lists_what_a_3_11_0_project_must_change |
| 3.12-08 | the trunk and grant tests, the validator and the replays; CI ran the whole gate; D-103 | test_land: test_a_finding_its_own_lens_confirms_as_fixed_leaves_the_advice_and_is_still_named |
| 3.12-09 | the grant and guard tests, the validator and the replays; CI ran the whole gate; D-103 | test_land, test_hooks_guards |

The gate on the tree of 3.12-07, on Python 3.12.12: `python3 -m pytest -q`, 1,059 passed and 2,245 subtests passed in 42 min 20 s, the replays on Python 3.9 among them; `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event` (with both grant scenarios) and `replay production` pass. Always loaded is unchanged (5,982 characters). After it came this paragraph, 3.12-08 and 3.12-09, which CI gated on their own pull requests.

Not verified in 3.12.0: no model has run a night under a grant of either scope, and nothing ran in a real Claude Code session or on real GitHub. The tests use scratch repositories and a fake `gh`, and the word `delegate on` reads was typed through a pseudo-terminal. The live check was a shell command on the checkout, never a public address. The migration from 3.11.0 was tried in scratch folders, its pull request was not. A second look at 3.12-06 and 3.12-08 ran, and its findings are fixed in 3.12-09, as are those of a third look at 3.12-09 itself. The last three fixes had tests and CI, and no further review.

## v3.13.0

A delegate grant in production, invariants with a test, a wider completion bar and review rounds that end, on `dev` at 3.12.0. The decisions are D-105 and D-106. Paid runs: none.

| v3.13 layer | Gate that passed | Tests that prove it |
|---|---|---|
| 3.13-01 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_studio, test_land |
| 3.13-02 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_studio, test_merge_policy, test_land |
| 3.13-03 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_studio, test_hooks_guards, test_modules |
| 3.13-04 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land |
| 3.13-05 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_team_check, test_bundle |
| 3.13-06 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_ideation, test_studio |
| 3.13-07 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land: LaterRoundTests, test_merge_policy |
| 3.13-08 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_merge_policy: AfterRoundOneTests, test_land |
| 3.13-09 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_merge_policy: LightStateTests, test_land |
| 3.13-09b | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land: EventLandingTests, test_merge_policy |
| 3.13-10 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land, `replay production` |
| 3.13-10b | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land: StoredResultTests, test_studio |
| 3.13-11 | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | `replay event`, `replay production` |
| 3.13-11b | the touched test files and the validator; CI ran the whole gate on its pull request; D-105 | test_land, test_merge_policy, test_studio, test_hooks_guards, test_team_check |
| 3.13-12 | the touched test files and the validator; CI ran the whole gate on its pull request; D-106 | test_release: test_all_three_manifests_say_3_13_0, test_the_readme_lists_what_a_3_12_0_project_must_change |

The gate on the release tree: `validate_bundle.py --report --budget`, `evals/run.py policy`, `replay event`, `replay prototype` and `replay production` pass on Python 3.12.12 and on `/usr/bin/python3` 3.9.6 on a Mac; `lenses --check` and `claude plugin validate . --strict` pass. The whole test suite ran in CI on each pull request (Ubuntu, Python 3.12), not on the Mac, where only the touched test files ran. Two things the wide runs caught after a layer was pushed, both fixed in that layer: tests that counted on two fixer rounds in a prototype (3.13-09), and a report 29 words over its screen (3.13-10).

Not verified in 3.13.0: nothing ran in a real Claude Code session or on real GitHub. `gh` is a stand-in in every test and replay, so a grant that opens or ends through a pull request, a protected branch and a comment on a changed contract have only been played. No model has run a night under a grant, and no lens agent has read a second round or been a second reader. No project has measured whether the rounds now end sooner, or how much time the slow test files save. The two limits in "the first review is too weak", the 10 lines of "the same place" and the 3 hours of a late checkpoint are choices, not measurements. The migration was tried in scratch folders, its pull request was not.

## Layers the orchestrator sent back after reading the diff

The gate was green each time. The diff showed a claim the tests did not cover.

- **08 (event trunk mode).** The checkpoint moved the default branch. Promotion became the builder's act: `land.py promote` fast-forwards to the last checkpoint tag and its permission prompt is the approval (Q-005).
- **15a (P0 review fixes).** The independent review found that the integration branch name was taken from the checkout, so a local edit could name the default branch. The project file on `origin/<integration>` must now name the same branch, and the integration branch is never the default branch (Q-017).
- **21 and 22 (briefs, factory).** The inbox got the comment author and the quoting wrong. The fix is tested: a stranger's comment is listed and never read as the builder, and a comment body never becomes shell syntax in a printed command.
- **23 (doubt pass, sources).** A lens safety rule was lost to the word ceiling. It was restored inside the ceiling.
- **24 (UI proof).** A UI change that named no `BH-` id skipped the proof check. It is now a doubt in `hero` and `on`, and `land.py commit` refuses it (Q-027).
- **26 (mechanism ledger).** The ledger under-cited the failures behind its mechanisms. Rows were corrected to cite their sources, and `validate_bundle.py` fails a missing or malformed `answers`.
- **33 (paid calls).** The agent could write the paid marker itself. `guard_paid_run` now denies any command that names the marker, and the generated settings deny Write and Edit on it (Q-031).
- **43 (fixer routing).** The filter for findings outside the diff stripped every leading dot, so a finding on a dot-file inside the diff (`.swiftlint.yml`), or one written as `path:line`, was read as outside: it became a ticket, its lens stopped failing and the change merged. Only a leading `./` and a trailing `:line` are removed now, with a table row per case. A hand-edited project file with the fixer on and the verifier off stacks.
- **44 (base copy).** The merge guard compared the checkout's scripts with the integration branch but did not see an untracked module (`scripts/studio/json.py`), which the checkout's `land.py` would import before the hand-over. Untracked `.py` files count now.
- **46 (release gate on constraints).** The gap line told the builder to run `constraints init --force --set C-1=none`, and `--force` reset every other row to its default, so a second answer destroyed the first. `--force` keeps every row the call does not name.

## What the gate at layer 36 missed

The builder found both after "all green" was reported, so they are named here.

- **Python 3.9.** The suite ran on Python 3.12 only. `land.py` did not run on the system Python of macOS (3.9.6). Layer 37 declares 3.9 as the minimum and tests it.
- **A hollow replay.** `replay production` passed while its report said "Human load: unavailable": the scratch project had no `studio.py`. Layer 38 installs it and fails the replay on that line.
- **The disk.** The disk of the build machine filled during layer 42 and no command could start. The tests were suspected. Measured afterwards: the suite left about 30 small folders per run (44 MB in a day), which layer 45 removes; the two large folders in the temporary directory were not made by this suite. What filled the disk was not found.

## Open questions

Every `Q-` in `docs/v3/OPEN_QUESTIONS.md` (49 entries), with its settling act. "Settled" means a later layer or the orchestrator closed the question; the rest wait for the builder.

### Q-001 The model-backed ideation flows were not run (2026-11-30, at c575844)

- **Settling act:** the builder runs `python3 evals/run.py flow ideation-pro` (then `ideation-max`) and reads the summary.
- **State:** Partly settled 2026-12-03: `flow ideation-pro` ran on 3.4 with the builder's yes, 15 of 15 graders (D-046). `ideation-max` was not run

### Q-002 The installer for other hosts does not copy `commands/` (2026-11-30, layer 05)

- **Settling act:** the builder decides whether to move the text into `skills/product-studio/references/` (reachable everywhere) with the command pointing at it, or to teach the installer to copy `commands/`.
- **State:** open

### Q-003 Which leverage-map rows need a licence class (2026-11-30, layer 07)

- **Settling act:** the builder says whether built components that embed borrowed data (for example a trained model) must be listed too.
- **State:** open

### Q-004 Which six lenses production runs (2026-11-30, layer 08)

- **Settling act:** the builder names the sixth lens for production, or confirms the five.
- **State:** Settled 2026-12-01 by the builder: D-003 (layer 42) in `docs/v3/DECISIONS.md`.

### Q-005 The checkpoint promotes without a person (2026-11-30, layer 08)

- **Settling act:** the builder confirms, or asks for a high or critical finding to hold the promotion.
- **State:** Settled 2026-11-30 by the orchestrator: CV-7 holds in trunk mode; the checkpoint asks, `land.py promote` moves the branch with the person's approval.

### Q-006 Production's merge policy stays `ask` (2026-11-30, layer 08)

- **Settling act:** layer 09 (spine and leaf) changes the production policy, or the builder keeps `ask`.
- **State:** Settled 2026-11-30 by layer 09: production defaults to `stack_on_doubt` with spine; `ask` stays valid, and a production project that ran on `ask` keeps it on load.

### Q-007 Which leaf doubts go to the fixer (2026-11-30, layer 09)

- **Settling act:** the builder says which of size, confidence and a missing verdict a fixer round may answer.
- **State:** Settled 2026-12-01 by the builder: D-004 (layer 43) in `docs/v3/DECISIONS.md`.

### Q-008 A leaf pull request in event and prototype (2026-11-30, layer 09)

- **Settling act:** the builder says whether a leaf pull request in these states merges and writes its findings as fix slices.
- **State:** Settled 2026-12-01 by the builder: D-004 (layer 43) in `docs/v3/DECISIONS.md`.

### Q-009 What the auto-land rate counts (2026-11-30, layer 10)

- **Settling act:** layer 14 writes a landing record, or the builder names the denominator they want.
- **State:** Settled (2026-11-30, layer 14): the rate is leaf runs with outcome `landed` over all leaf runs in `.product-studio/runs.jsonl`, `n/a` with none.

### Q-010 When a report says BLOCKED (2026-11-30, layer 10)

- **Settling act:** the builder reads one real report and says whether a failing verdict should also block.
- **State:** open

### Q-011 What "an unpinned spine change asks" does (2026-11-30, layer 12)

- **Settling act:** layer 17 writes the status where `land.py` reads it, or the builder says asking should be a queued question in the report instead of a hold.
- **State:** Settled (2026-11-30, layer 17): `mutation_check.py` writes the status to `<git dir>/studio/mutation/<sha>.json`, where `land.py` reads it. Asking is now a question in the stack message: an `unpinned` spine change is a doubt and stacks under `stack_on_doubt`, instead of the hold.

### Q-012 Shared code beside a tagged test (2026-11-30, layer 12)

- **Settling act:** the builder reads the first stacked change of this kind and says whether shared test code should be leaf.
- **State:** open

### Q-013 Skips the classifier cannot see (2026-11-30, layer 12)

- **Settling act:** the builder names the test plan and data-deletion paths of the first production project, and they join the defaults.
- **State:** Partly settled 2026-11-30 by layer 13: `**/*.xctestplan` is a sensitive path, so a test plan change stacks like CI configuration. A runner's own configuration and data-deletion paths stay open.

### Q-014 `.env.example` and the `Read(**/.env.*)` deny rule (2026-11-30, layer 13)

- **Settling act:** the builder chooses between keeping the wide rule and naming the real files instead (`.env.local`, `.env.production`, ...), or Claude Code documents a negated pattern in permission rules.
- **State:** Settled 2026-12-01 by the builder: D-001 (layer 40) in `docs/v3/DECISIONS.md`.

### Q-015 Is the sandbox on in every state? (2026-11-30, layer 15a)

- **Settling act:** the builder decides whether the sandbox is on in every state.
- **State:** Settled 2026-12-01 by the builder: D-002 (layer 41) in `docs/v3/DECISIONS.md`.

### Q-016 `land.py auto` checks the gate files with the code it checks (2026-11-30, layer 15a)

- **Settling act:** run the loop eval on a host without hooks.
- **State:** Settled 2026-12-01 by the builder: D-005 (layer 44) in `docs/v3/DECISIONS.md`.

### Q-017 Trunk mode takes the name of the integration branch from the checkout (2026-11-30, layer 15a)

- **Settling act:** the builder decides whether the trunk commands read the branch name from the default branch's project file instead.
- **State:** Settled 2026-11-30 in layer 15a by the orchestrator: the project file on `origin/<integration>` must name that same branch as `merge.integration_branch`, and the integration branch is never the default branch, or the trunk commands refuse.

### Q-018 Verifier: unchecked findings, the taste lens and the severity cut (2026-11-30, layer 16)

- **Settling act:** the builder reads the first production run's trace and says whether an unchecked finding should instead fall through to the fixer, and whether taste findings need a verifier.
- **State:** Settled 2026-12-07: the verifier was removed (D-065)

### Q-019 What counts as a test file for revert-and-rerun (2026-11-30, layer 17)

- **Settling act:** the builder reads the first production `unpinned` or `no_drill` record and says whether a project needs its own test paths (a `profile.merge` list) or whether intent files should be left out of the revert.
- **State:** open

### Q-020 What the citation check scans and what counts as a citation (2026-11-30, layer 18)

- **Settling act:** the builder reads the first production run where the check fails and says whether markdown files, lists such as `(D-001, D-002)`, or closed entries should be treated differently.
- **State:** open

### Q-021 Who keeps the slice fields current (2026-11-30, layer 19)

- **Settling act:** the builder reads the first production run with slices and says whether `land.py` or `studio.py run` should count gate failures itself.
- **State:** open

### Q-022 What the constraint defaults are and what an unchecked row means (2026-11-30, layer 20)

- **Settling act:** the builder reads the first production `CONSTRAINTS.md` and says which numbers, commands and on_fail values they want as the defaults, and whether an unchecked `block` row should stop a merge.
- **State:** open

### Q-023 How a comment is told from a hedge, and who is the builder (2026-11-30, layer 21)

- **Settling act:** the builder reads the first production `land.py inbox` output that sorted a comment wrongly and says which words should move.
- **State:** open

### Q-024 Glossary note rule (2026-11-30, layer 21)

- **Settling act:** the builder reads the first brief with a note they did not want and says whether a stop list is needed.
- **State:** open

### Q-025 What counts as a brief, and whether a missing FACTORY.md fails (2026-11-30, layer 22)

- **Settling act:** the builder reads the first production `ready-for-human` item and says whether the brief may live in a comment, and whether a missing FACTORY.md should fail.
- **State:** open

### Q-026 Where the doubt pass is switched on, and how the lens reads the doc (2026-11-30, layer 23)

- **Settling act:** the builder reads the first production doubt reply and the first sources finding and says whether the field is wanted, whether the lens should fetch, and whether the lead should run a script for the spine test.
- **State:** open: the doubt lens was removed 2026-12-07 (D-065) and restored as safety 2026-12-08 (D-064 and D-065 addenda), so both halves are open

### Q-027 Which behaviors a UI change touches, and how the hero flow is marked (2026-11-30, layer 24)

- **Settling act:** the builder reads the first prototype or production UI change and says whether an unnamed UI change should be a doubt, and whether a proof needs a stricter check than its path.
- **State:** Settled (orchestrator, 2026-11-30): a UI change that names no `BH-` id is a doubt in `hero` and `on`, and `land.py commit` refuses it: "a UI change that names no behaviour: its proof cannot be checked; name the BH- id it serves". In `hero`, naming only non-hero behaviors needs no proof.

### Q-028 What a repeat is, and what "three skips in a row" means (2026-11-30, layer 28)

- **Settling act:** the builder reads the first real lesson offer (or its absence) after a week of signals and says whether it came too early, too late, or on the wrong concept.
- **State:** open

### Q-029 Task type, the sampled landing, and where the release plan is read from (2026-11-30, layer 29)

- **Settling act:** the builder labels a few pull requests, reads the first report with a sample and says whether the types and the sampling are useful, and whether the release plan should be read from `origin/<integration>` instead.
- **State:** open

### Q-030 What a session is, what a checkpoint is, and where CODING_STANDARDS.md installs (2026-11-30, layer 30)

- **Settling act:** the builder runs a week of production sessions, then says whether 1 in 5 felt right and whether a prototype wants the standards file at all.
- **State:** open

### Q-031 Who can write the paid-run marker, and what a refused spend does to the ledger (2026-12-01, layer 33)

- **Settling act:** the builder says whether a refused spend should leave a row marked refused.
- **State:** Settled (2026-12-01, orchestrator review): the marker half. `guard_paid_run` denies any Bash command that names the marker, and the generated settings deny Write and Edit on it. The ledger half stays as chosen.

### Q-032 What counts as a recorded slice, and the tokens per role (2026-12-01, layer 35)

- **Settling act:** the builder runs `bench` on the first 30 real slices and says whether the rows mean what they expected, and whether `land.py` should write the models too.
- **State:** open

### Q-033 The trigger eval did not run after two skill descriptions changed (2026-12-01, layer 36)

- **Settling act:** the builder runs `python3 evals/run.py triggers --skill product-studio --runs 3` and the same for `review-loop`, and reads the summary.
- **State:** Partly settled 2026-12-03: the `product-studio` half ran on 3.4.0, its own cases 24 of 24 should and 18 of 18 should-not runs (D-048). The `review-loop` half was not run

### Q-034 Protected lines for agents with no version 2 wording, and the report ceiling (2026-12-01, layer 39)

- **Settling act:** the builder says whether the report words should move into the validator, and whether the verifier and the completer should carry these lines.
- **State:** open

### Q-035 A constraint that is "not set" passes in production (2026-12-01, layer 46)

- **Settling act:** the builder confirms, or asks for `not set` to stack every pull request, or for no gate.
- **State:** open

### Q-036 Who may write docs/ATTRIBUTION.md and the leverage map? (2026-12-01, layer 3.1-14)

- **Settling act:** the builder says whether those two files should also be intent files, or whether the class of a row needs a second check.
- **State:** Partly settled 2026-12-01 by the builder: D-018 (layer 3.1-15) in `docs/v3/DECISIONS.md` makes `docs/ATTRIBUTION.md` a spine path in production and keeps a landed risky row blocking until its removal has landed. The leverage map, a row classed wrong and an asset never listed stay as chosen.

### Q-037 The always-loaded row is 2,008 real tokens against a ceiling of 1,500 (2026-12-04, 3.5.0 item 4)

- **Settling act:** the builder picks one: a D- that raises the always-loaded ceiling to 2,100 real tokens, or trimmed skill descriptions that keep every trigger phrase, with a paid trigger run after.
- **State:** Settled 2026-12-04 by the builder: D-059 in `docs/v3/DECISIONS.md`. The ceiling is 2,100 real tokens, a unit conversion of the old 1,500 at characters / 4, and the row is frozen at 5,997 characters (2,008 real tokens), in characters so a ratio refresh does not move it.

### Q-038 Questions from subagents and workflows (2026-12-07, 3.6.0 PR 5)

- **Settling act:** the builder says whether to build it, after the next real project.
- **State:** open

### Q-039 A short decision brief at each decision point (2026-12-07, 3.6.0 PR 5)

- **Settling act:** the builder says yes or no.
- **State:** open

### Q-040 The ADR folder when the builder limits where files may be written (2026-12-07, 3.6.0 PR 5)

- **Settling act:** the builder names the case, or a project hits it.
- **State:** open

### Q-041 Teams of several people with their own agents and branches (2026-12-07, 3.6.0 PR 5)

- **Settling act:** a real team project uses the bundle, or the builder asks.
- **State:** open

### Q-042 The safety floor outside a studio project (2026-12-07, 3.6.0 PR 5)

- **Settling act:** the builder says yes, with the line it replaces, or no.
- **State:** open

### Q-043 Max without Ultracode: which orchestrator runs? (2026-12-07, 3.6.0 PR 5)

- **Settling act:** one Max session with Ultracode off, run by the builder.
- **State:** open

### Q-044 Restore lens-validation-impact if a builder's prototype pilot runs through review-loop (2026-12-08, 3.6.0 PR 6)

- **Settling act:** the pilot runs through review-loop in the prototype state; then restore the lens (b002357 has it) and decide its kind.
- **State:** open

### Q-045 A cap on attempts at the local gates before a pull request (2026-12-12, after 3.8.0)

- **Settling act:** a run in a real project retried the same failing gate 3 or more times, shown by `friction.jsonl` or a transcript.
- **State:** open

### Q-046 Stop the fixer early when a round repeats the findings of the round before (2026-12-12, after 3.8.0)

- **Settling act:** in a real project, pull requests that used every round, held or stacked, ended with the findings of the round before. Read the rounds in `studio/rounds/<pr>.json` and the findings of each commit in `studio/verdicts/<sha>/`, both under the git common directory of the clone that ran them. `runs.jsonl` alone cannot show it: a held pull request writes no line there. Compare the verdicts from commit to commit as well: the counter moves only when a session runs `verdict.py round`, so a fix made without it is not counted.
- **State:** open

### Q-047 A fresh start from the task statement once the rounds are used up (2026-12-12, after 3.8.0)

- **Settling act:** the same records as Q-046, which show pull requests that used every round and ended with the findings of the round before.
- **State:** open

### Q-048 An exploratory agent that drives the running app the way a user would (2026-12-12, after 3.8.0)

- **Settling act:** a person finds a bug in a real project that the journey tests missed.
- **State:** open

### Q-049 Agents read the live view hierarchy before a UI edit (2026-12-12, after 3.8.0)

- **Settling act:** a UI edit in a real project lands on the wrong element.
- **State:** open

### Q-050 Fetch the demo address instead of trusting the line (2026-12-18, D-077)

- **Settling act:** a real project fills "Live since" while the address does not answer, or a demo is lost to an address that a check would have caught.
- **State:** open

### Q-051 Where an adopted lock hands over (2026-12-18, D-077)

- **Settling act:** a real project runs an adopted lock and team-forge either helps the builder's part or is skipped by hand.
- **State:** open

## Model-backed evals that were not run

None of these ran after any change in this stack. Each costs usage and each prints its ceiling first.

- `python3 evals/run.py triggers`: ran in full on 3.5.0, 78 cases at 3 runs each, in the evals' own configuration folder (D-061).
- `python3 evals/run.py lenses` (D-081): ran once on 2026-12-20, all 13 cases, 0.64 USD at list price, and once more for the correctness cases after D-087, 0.20 USD. Results in D-087. One run each, so not yet a baseline to compare a brief change with.
- `python3 evals/run.py flow setup`, `flow ideation-pro`, `flow ideation-max` (Q-001), `flow team-forge-pro`, `flow team-forge-max`.
- `python3 evals/run.py loop` (one full loop in a scratch project with real lens agents).

## Not verified

- Written at 3.0.0 and corrected at 3.9.0: the trigger cases ran in full on 3.5.0 (D-061) and one ideation flow on 3.4 (D-046). No other flow and no loop has run since version 3 began; the rest is proved by unit tests and the no-model replays only.
- Nothing ran against real GitHub. The tests use a scratch repository and a fake `gh`.
- Nothing ran in a real sandbox, so the Bash sandbox and its network allowlist are settings that were written and checked as text, not shown to confine a command.
- Nothing ran on a simulator: UI proof is checked as a file under `docs/agent/proof/`, not as a real screenshot.
- Nothing ran through a real model switch: the instruction audit was tested with a changed model id in a fixture.
- The official `claude plugin validate` was not run in this layer.
- `docs/dry-run.md` was updated by reading the scripts' `--help`, not by following it in a session.
- The unit suite did not run on Python 3.9: that Python has no pytest. On 3.9 only the validator, the two replays, the policy eval and `tests/test_python_floor.py` (which compiles every script for 3.9) ran.
- Layers 37 to 46 had no independent review like the one behind layer 15a. Each was accepted on the wider gate and a read of its diff by the orchestrator, which wrote the briefs.
- The base copy of layer 44 was tested in a scratch repository with a fake `gh`. The guard that refuses a drifted checkout never ran in a real Claude Code session.
- D-004 lets a pull request merge when its only findings of medium or higher point outside its diff. No test or eval shows how often a lens points at a file the change broke without touching it.

Skill descriptions, from `git diff c575844..HEAD --stat -- skills/*/SKILL.md`: five SKILL.md files changed. Two changed their description line. `product-studio` now says `prototype` where it said `mvp`, and `review-loop` now names landing a slice and a checkpoint in trunk mode. `graduate`, `ideation-lab` and `team-forge` changed only below the description. A changed description needs the trigger eval, and it was not run (Q-033).

## The project file schema

`VERSION` in `studio.py` stays `product-studio/v2` on purpose: a version 2 project file must keep loading, and a new field gets its default when the file is loaded.
