# Audited models

Retrain: `git clone https://github.com/planemad/india-environmental-approvals /tmp/pv`
then `python ml/train_models.py /tmp/pv/csv backend/app/ml_models` (versions in backend/requirements.txt).

Results on later applications the models never saw (details in backend/app/ml_models/model_cards.json):

| Task | Result | Served |
| --- | --- | --- |
| Approved within 180 days | model AUC 0.757, historical rate 0.764 | historical rate |
| Approved within 365 days | model AUC 0.748, historical rate 0.782 | historical rate |
| Rejection or return risk | AUC 0.790 vs 0.754; MP only 0.68 | model, as a review flag |
| Sector from description | accuracy 0.94 (majority guess 0.57), macro-F1 0.46 | model, as a suggestion |

Approval rates have risen over time, so past rates and the models tend to under-predict.
Excluded as leaking the outcome: Category, Project Category and its code, Organization Legal Status.
The older survival and outcome-screening models under backend/models still use these fields;
do not quote their scores until they are retrained without them.
DHI and diversion stay rule-based: there are no labelled Indore court or diversion outcomes.
Data: PARIVESH (MoEFCC) via planemad/india-environmental-approvals, ODbL 1.0.
