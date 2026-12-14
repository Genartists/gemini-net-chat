from pathlib import Path

from server.database import get_history, get_last_interaction_id, init_db, save_exchange


def test_init_and_empty_history(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    init_db(db)

    history = get_history(db_path=db)
    assert history == {
        "total_messages": 0,
        "avg_latency_ms": 0.0,
        "total_tokens": 0,
        "messages": [],
    }
    assert get_last_interaction_id("missing", db_path=db) is None


def test_save_exchange_tracks_sessions_and_stats(tmp_path: Path) -> None:
    db = tmp_path / "test.db"
    init_db(db)

    save_exchange(
        session_id="sess_a",
        client_ip="192.168.1.50",
        prompt="First",
        reply="Reply 1",
        model="gemini-4-hydrogen",
        interaction_id="int_1",
        latency_ms=100.0,
        usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        db_path=db,
    )
    save_exchange(
        session_id="sess_a",
        client_ip="192.168.1.50",
        prompt="Second",
        reply="Reply 2",
        model="gemini-4-hydrogen",
        interaction_id="int_2",
        latency_ms=200.0,
        usage={"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
        db_path=db,
    )
    save_exchange(
        session_id="sess_b",
        client_ip="192.168.1.99",
        prompt="Other",
        reply="Reply B",
        model="gemini-4-hydrogen",
        interaction_id="int_b",
        latency_ms=300.0,
        usage={"input_tokens": 5, "output_tokens": 5, "total_tokens": 10},
        db_path=db,
    )

    assert get_last_interaction_id("sess_a", db_path=db) == "int_2"
    assert get_last_interaction_id("sess_b", db_path=db) == "int_b"

    all_history = get_history(db_path=db)
    assert all_history["total_messages"] == 3
    assert all_history["avg_latency_ms"] == 200.0
    assert all_history["total_tokens"] == 55
    assert [m["interaction_id"] for m in all_history["messages"]] == [
        "int_b",
        "int_2",
        "int_1",
    ]

    sess_a_history = get_history(session_id="sess_a", db_path=db)
    assert sess_a_history["total_messages"] == 2
    assert sess_a_history["avg_latency_ms"] == 150.0
    assert sess_a_history["total_tokens"] == 45
    assert [m["prompt"] for m in sess_a_history["messages"]] == ["Second", "First"]
