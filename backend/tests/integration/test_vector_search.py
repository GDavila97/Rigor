from math import cos, pi, sin, sqrt
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import StatementError

from rigor.adapters.postgres.tables.sources import EMBEDDING_DIMENSION
from rigor.bootstrap import Container
from rigor.domain.accounts import UserAccount
from rigor.domain.operations import ModelVersion
from support.factories import (
    DIMENSION,
    add_full_project,
    make_passage,
    make_source_text,
    unit_vector,
)

pytestmark = pytest.mark.integration


def rotated(angle: float) -> tuple[float, ...]:
    """Vector unitario entre los dos primeros ejes, a ese ángulo del primero."""
    return (cos(angle), sin(angle), *unit_vector(0)[2:])


@pytest.fixture
def source_ids(container: Container, user: UserAccount, model: ModelVersion) -> tuple[UUID, UUID]:
    """Dos fuentes: la primera con tres pasajes con vector y uno sin él; la segunda con uno."""
    with container.open_unit_of_work() as work:
        full = add_full_project(work, user.id, model.id)
        first, second = (make_source_text(full.reference.id) for _ in range(2))
        work.source_texts.add(first)
        work.source_texts.add(second)
        vectors = {"exacto": unit_vector(0), "cercano": rotated(pi / 4), "lejano": unit_vector(2)}
        work.source_texts.add_passages(
            [
                make_passage(first.id, text=name, embedding=vector, embedding_model_id=model.id)
                for name, vector in vectors.items()
            ]
            + [
                make_passage(first.id, text="sin vector"),
                make_passage(
                    second.id, text="ajeno", embedding=unit_vector(0), embedding_model_id=model.id
                ),
            ]
        )
        work.commit()
    return first.id, second.id


def test_orders_by_cosine_distance_within_the_given_sources(
    container: Container, source_ids: tuple[UUID, UUID]
) -> None:
    with container.open_unit_of_work() as work:
        matches = work.source_texts.search_passages(unit_vector(0), source_ids[:1], limit=20)

    assert [match.passage.text for match in matches] == ["exacto", "cercano", "lejano"]
    assert [match.distance for match in matches] == pytest.approx([0, 1 - 1 / sqrt(2), 1], abs=1e-6)
    assert matches[0].passage.embedding == unit_vector(0)


def test_limits_results_and_distance(container: Container, source_ids: tuple[UUID, UUID]) -> None:
    with container.open_unit_of_work() as work:
        search = work.source_texts.search_passages
        closest = search(unit_vector(0), source_ids[:1], limit=1)
        near = search(unit_vector(0), source_ids[:1], limit=20, max_distance=0.5)

    assert [match.passage.text for match in closest] == ["exacto"]
    assert [match.passage.text for match in near] == ["exacto", "cercano"]


@pytest.mark.usefixtures("source_ids")
def test_the_hnsw_index_serves_cosine_searches(container: Container) -> None:
    with container.engine.connect() as connection:
        connection.execute(text("SET LOCAL enable_seqscan = off"))
        plan = connection.scalars(
            text(
                "EXPLAIN SELECT id FROM passage ORDER BY embedding <=> CAST(:v AS vector) LIMIT 5"
            ),
            {"v": str(list(unit_vector(0)))},
        ).all()

    assert any("Index Scan using ix_passage_embedding" in line for line in plan)


def test_the_index_finds_filtered_results_beyond_its_first_candidates(
    container: Container, source_ids: tuple[UUID, UUID], model: ModelVersion
) -> None:
    first, second = source_ids
    with container.open_unit_of_work() as work:
        work.source_texts.add_passages(
            [
                make_passage(second, embedding=rotated(step / 300), embedding_model_id=model.id)
                for step in range(1, 201)
            ]
        )
        work.commit()

    # Convertir el id a texto descarta el índice de source_text_id: solo queda recorrer el HNSW.
    query = (
        "SELECT text FROM passage WHERE CAST(source_text_id AS text) = :source"
        " ORDER BY embedding <=> CAST(:v AS vector) LIMIT 2"
    )
    values = {"source": str(first), "v": str(list(unit_vector(0)))}
    with container.engine.connect() as connection:
        connection.execute(text("SET LOCAL enable_seqscan = off"))
        plan = connection.scalars(text(f"EXPLAIN {query}"), values).all()
        found = connection.scalars(text(query), values).all()

    assert any("Index Scan using ix_passage_embedding" in line for line in plan)
    assert found == ["exacto", "cercano"]


def test_rejects_a_vector_of_another_dimension(
    container: Container, source_ids: tuple[UUID, UUID], model: ModelVersion
) -> None:
    assert EMBEDDING_DIMENSION == DIMENSION
    passage = make_passage(source_ids[0], embedding=(1.0, 0.0), embedding_model_id=model.id)

    with container.open_unit_of_work() as work, pytest.raises(StatementError):
        work.source_texts.add_passages([passage])
