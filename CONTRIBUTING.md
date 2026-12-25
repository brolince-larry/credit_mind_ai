# Contributing

1. Branch from `master`: `git switch -c feature/short-name`.
2. Add or update tests with the change.
3. Run `python -m pytest`, and in `frontend/` run `npm test` and `npm run build`.
4. Open a pull request. CI must pass before merging.

Never commit data, trained models, keys or real applicant information.

A change to the model, its inputs or the lending policy also needs: before and after accuracy and
fairness figures, an updated [model card](docs/MODEL_CARD.md), and approval from whoever owns
compliance.
