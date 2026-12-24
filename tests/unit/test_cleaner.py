from creditmind.data.transformation.cleaner import (
    apply_cleaning,
    clean_application,
    fit_medians,
    restore_missing,
)


def test_drops_impossible_incomes_and_reports_it(raw_applications):
    clean, report = clean_application(raw_applications)
    assert clean["SK_ID_CURR"].to_list() == [1, 2, 3]
    assert report["rows_dropped_income_errors"] == 1


def test_unemployed_placeholder_is_flagged_and_imputed(raw_applications):
    clean, _ = clean_application(raw_applications)
    assert clean["FLAG_UNEMPLOYED"].to_list() == [0, 1, 0]
    # median of the two real values, -3652 and -730
    assert clean["DAYS_EMPLOYED"][1] == -2191


def test_missing_external_scores_are_flagged_before_filling(raw_applications):
    clean, _ = clean_application(raw_applications)
    assert clean["EXT_SOURCE_1_MISSING"].to_list() == [1, 0, 0]
    assert clean["EXT_SOURCE_1"][0] == 0.5


def test_family_sizes_are_capped(raw_applications):
    clean, _ = clean_application(raw_applications)
    assert clean["CNT_CHILDREN"].max() == 5
    assert clean["CNT_FAM_MEMBERS"].max() == 6


def test_missing_scores_can_be_kept_missing_in_training_and_live(raw_applications):
    medians = fit_medians(raw_applications)
    trained = restore_missing(clean_application(raw_applications)[0])
    without_fill = {k: v for k, v in medians.items() if not k.startswith("EXT_SOURCE")}
    live = apply_cleaning(raw_applications.head(3), without_fill)
    for column in ["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]:
        assert trained[column].to_list() == live[column].to_list()
        assert trained[column].null_count() == 1
