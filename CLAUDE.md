# Session rules

Read these files before any task: `docs/README.md`, `docs/1-overview/PROJECT-STATE.md`, `docs/1-overview/design.md` and `docs/tracker.md`. Facts live there, not here.

## Branches and commits

- Work on a branch. Never commit to `main`.
- Before every commit, run `git branch --show-current`. If it prints `main` or `bmwlab-main`, STOP and ask Ravi. Never commit on a branch Ravi has merged or deleted.
- You can run `git fetch origin` and `git fetch bmwlab` at the start of a round.
- Never merge, push or pull. Ravi merges and pushes.
- Ravi is the only author. Add no trailers of any kind.
- The subject is one plain lowercase sentence with no prefix.
- Never rewrite an existing commit.

## Tests

- Run the tests of the changed code while you work.
- Run `python3 -m tests.test_correctness` before the final commit of a branch that changes code.
- Read the result first. Then commit as a separate command.
- Never commit when a test fails.

## Scope

- Do only the current task. Do not start the next round.
- If you find another bug, add a TB row to `docs/tracker.md`. Do not fix it (TD14).
- Treat other repositories as read-only.
- Do not delete data.

## Live systems

- Run no command on StarlingX, the SMO, joule, kepler or galileo unless Ravi asks for it in that task.
- Use no `kubectl`, `system` or `ssh` without that request.

## Secrets

- Never print, copy or commit a secret.
- Never open `.env` files, private values files or kubeconfig files.
- Scan the staged diff for secrets before every commit.
- If you find a secret, report only the file and the line.

## Text

- Follow the rules in `docs/README.md`, section 2.
- Write no throughput limits, maximum rates or link limits of the lab nodes.
- A guide with host steps (`influx-shipper.md`, `deploy-daemonset.md`, `host-service.md`, `run-a-measurement.md`) starts with one variables block: `GALILEO`, `JOULE`, `KEPLER`, as in `lab-parameters.md`. Every command uses the variables. No `<...>` placeholder in a command block. Each block has its host as the title.
- Take every fact from the code or the documents. Never invent a value.

## End of a task

- Update `PROJECT-STATE.md`, `tracker.md` and every document that the task affects.
- Report in the chat. Mark each fact as verified or assumed.
