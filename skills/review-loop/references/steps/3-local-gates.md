# Step 3. Local gates

**3. Local gates.** The hooks run on their own: format after each edit, secrets guard before each write, and build plus tests when the turn ends (`verify_on_stop`, which skips itself on a second stop so it cannot loop). On a host without hooks, run the build and test commands yourself before going on.
