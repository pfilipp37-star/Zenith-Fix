from benchmark_geolocation import distance_km, evaluate
import pytest


def test_identical_coordinates_have_zero_error():
    assert distance_km(51.0, 5.0, 51.0, 5.0) == 0


def test_dateline_wrap_is_short_route():
    assert 20 < distance_km(0, 179.9, 0, -179.9) < 23


def test_evaluation_counts_failures_separately():
    rows=[
        {'status':'done','predicted_latitude':'0','predicted_longitude':'0',
         'truth_latitude':'0','truth_longitude':'0'},
        {'status':'sky_only'},
        {'status':'done','predicted_latitude':'bad','predicted_longitude':'0',
         'truth_latitude':'0','truth_longitude':'0'},
    ]
    result=evaluate(rows)
    assert result['samples']==3
    assert result['successful_solutions']==1
    assert result['failed_or_missing']==2
    assert result['median_error_km']==0
    assert result['success_rate']==pytest.approx(1/3)
