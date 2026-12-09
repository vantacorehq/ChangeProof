# Publish ChangeProof

The repository metadata and GitHub topic list are maintained in this project. To create the public repository, push the source, publish the annotated version tag, apply GitHub Topics, and create the release, run the idempotent publishing script from this directory:

```bash
gh auth login
bash scripts/publish.sh v0.2.0
```

The default target is `vantacorehq/ChangeProof`. To publish under another owner or repository, set `CHANGEPROOF_REPO=owner/name`.

## Git tag

The script creates and pushes the annotated Git tag `v0.1.0` (or the version supplied as its first argument). It does not overwrite an existing local tag.

## GitHub Topics

The script applies the following focused repository topics:

`python`, `pytest`, `testing`, `test-quality`, `regression-testing`, `test-coverage`, `mutation-testing`, `git`, `developer-tools`, `software-quality`, `continuous-integration`, `quality-assurance`, `test-automation`, `cli`, `test-engineering`.

GitHub Topics are repository metadata, not files in Git. The publishing script applies them through the GitHub CLI after authenticating.
