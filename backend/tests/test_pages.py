import pytest
from fastapi import HTTPException
from app.main import parse_pages

def test_parse_ranges():
    assert parse_pages("1,3-5",5)==[0,2,3,4]

def test_reject_out_of_bounds():
    with pytest.raises(HTTPException): parse_pages("1,6",5)

def test_reject_duplicates():
    with pytest.raises(HTTPException): parse_pages("1,1",5)
