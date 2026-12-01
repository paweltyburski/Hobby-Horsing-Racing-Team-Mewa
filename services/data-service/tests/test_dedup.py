from datetime import date, datetime

from data_service import db
from data_service.models import Event, Geo, Indoor, Price, SourceRef
from data_service.pipeline.dedup import merge, same_event, similar_titles
from data_service.pipeline.run import _store_event
from data_service.timeutil import TZ, now_utc


def ev(id_, title, hour=18, minute=0, source="a", **kw) -> Event:
    base = dict(
        id=id_, title=title, start_date=date(2026, 12, 5),
        start=datetime(2026, 12, 5, hour, minute, tzinfo=TZ) if hour is not None else None,
        all_day=hour is None, price=Price(kind="unknown"), category="inne",
        category_origin="derived",
        sources=[SourceRef(name=source, display_name=source, url=f"https://{source}.test/{id_}",
                           fetched_at=now_utc())],
    )
    return Event(**(base | kw))


def test_similar_titles():
    assert similar_titles(
        "Finał 35. Międzynarodowego Festiwalu Filmowego EUROSHORTS Młodych",
        "EUROSHORTS – Finał 35. Międzynarodowego Festiwalu Filmowego",
    )
    assert not similar_titles("Koncert kolęd", "Koncert jazzowy")
    assert similar_titles("Jucho", "JUCHO")


def test_same_event_rules():
    a = ev("a:1", "Podwieczorek noblowski z Anne Carson", 16)
    assert same_event(a, ev("b:1", "Podwieczorek noblowski – Anne Carson", 16, 10, "b"))
    assert not same_event(a, ev("b:2", "Podwieczorek noblowski – Anne Carson", 18, source="b"))
    far = ev("b:3", "Podwieczorek noblowski z Anne Carson", 16, source="b",
             geo=Geo(lat=54.5, lng=18.5, origin="source"))
    near = a.model_copy(update={"geo": Geo(lat=54.35, lng=18.65, origin="derived")})
    assert not same_event(near, far)


def test_merge_fills_gaps_without_overwriting():
    a = ev("a:1", "Jucho", price=Price(kind="paid", min=80, max=100, raw="80/100 zł"))
    b = ev("b:1", "Jucho", source="b", price=Price(kind="paid", raw="Wstęp Płatny"),
           indoor=Indoor(value=True, origin="source"), address="Stary Maneż")
    m = merge(a, b)
    assert m.price.min == 80  # nie nadpisujemy
    assert m.indoor.value is True and m.address == "Stary Maneż"  # uzupełniamy
    assert [s.name for s in m.sources] == ["a", "b"]


def test_store_merges_duplicate_from_other_source(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    now = now_utc()
    assert _store_event(conn, ev("nck:1", "Jarmarki świąteczne w dawnym Gdańsku | wykład", source="nck"), "nck", now) is False
    assert _store_event(conn, ev("jzg:9", "Jarmarki świąteczne w dawnym Gdańsku", source="jzg"), "jzg", now) is True
    rows = list(db.query_events(conn, db.EventQuery(date(2026, 12, 5), date(2026, 12, 5))))
    assert len(rows) == 1
    assert {s.name for s in rows[0].sources} == {"nck", "jzg"}
    # ponowne uruchomienie tego samego źródła nie tworzy kopii
    assert _store_event(conn, ev("jzg:9", "Jarmarki świąteczne w dawnym Gdańsku", source="jzg"), "jzg", now) is True
    assert len(list(db.query_events(conn, db.EventQuery(date(2026, 12, 5), date(2026, 12, 5))))) == 1


def test_primary_rerun_keeps_merged_sources(tmp_path):
    conn = db.connect(str(tmp_path / "t.sqlite"))
    now = now_utc()
    _store_event(conn, ev("nck:1", "Jarmarki świąteczne", source="nck"), "nck", now)
    _store_event(conn, ev("gpl:7", "Jarmarki świąteczne", source="gpl", organizer="NCK",
                          address="ul. Długa 1, Gdańsk"), "gpl", now)
    # źródło główne pobiera się znowu – nie może zgubić tego, co dołożył gdansk.pl
    _store_event(conn, ev("nck:1", "Jarmarki świąteczne (zmieniony tytuł)", source="nck"), "nck", now)
    [row] = db.query_events(conn, db.EventQuery(date(2026, 12, 5), date(2026, 12, 5)))
    assert row.title == "Jarmarki świąteczne (zmieniony tytuł)"  # świeże dane źródła głównego
    assert {s.name for s in row.sources} == {"nck", "gpl"}
    assert row.organizer == "NCK" and row.address == "ul. Długa 1, Gdańsk"
