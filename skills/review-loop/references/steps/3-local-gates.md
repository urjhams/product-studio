# Step 3. Local gates

**3. Local gates.** The secrets guard hook runs before each write. Run the build and test commands yourself before going on: `profile.testing.fast_cmd` when it is set, and `profile.gates.test_cmd`, the full suite, when the diff matches `profile.testing.e2e_trigger` (empty: `profile.merge.ui_paths`) or a release is next.
