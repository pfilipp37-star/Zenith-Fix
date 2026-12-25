from zenith.ascal_import import gate


def test_source_inlier_and_heldout_agreement_required():
    match={'x':'12.2','y':'41.7','KB+BC_5.5':'.8'}
    fit={'x':'12.2','y':'41.7','training_inlier':'True'}
    assert gate(match,fit)=='accepted_silver'
    assert gate(match,fit | {'training_inlier':'False'})=='not_source_training_inlier'
    assert gate(match | {'KB+BC_5.5':'2.1'},fit)=='heldout_residual_over_1px'
    assert gate(match | {'KB+BC_5.5':'nan'},fit)=='nonfinite_coordinate_or_residual'
    assert gate(match,fit | {'x':'13'})=='source_coordinate_disagreement'
