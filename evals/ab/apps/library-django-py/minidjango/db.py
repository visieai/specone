"""In-memory models: `Model` subclasses get an `objects` manager."""

from __future__ import annotations

from typing import Any, ClassVar

_MANAGERS: list[Manager] = []


class ObjectDoesNotExist(Exception):
    pass


class Manager:
    def __init__(self, model: type[Model]) -> None:
        self.model = model
        self.rows: dict[int, Model] = {}
        self.next_id = 1
        _MANAGERS.append(self)

    def create(self, **fields: Any) -> Any:
        obj = self.model(**fields)
        obj.id = self.next_id
        self.next_id += 1
        self.rows[obj.id] = obj
        return obj

    def all(self) -> list[Any]:
        return [self.rows[k] for k in sorted(self.rows)]

    def filter(self, **fields: Any) -> list[Any]:
        return [
            o for o in self.all() if all(getattr(o, k) == v for k, v in fields.items())
        ]

    def get(self, **fields: Any) -> Any:
        found = self.filter(**fields)
        if not found:
            raise self.model.DoesNotExist(
                f"{self.model.__name__} matching {fields} does not exist"
            )
        return found[0]

    def count(self) -> int:
        return len(self.rows)

    def delete(self, obj: Model) -> None:
        self.rows.pop(obj.id, None)


class Model:
    """Declare `fields` (name -> default); `objects` and `DoesNotExist` are added."""

    fields: ClassVar[dict[str, Any]] = {}
    objects: ClassVar[Manager]
    DoesNotExist: ClassVar[type[ObjectDoesNotExist]]

    def __init_subclass__(cls) -> None:
        cls.objects = Manager(cls)
        cls.DoesNotExist = type("DoesNotExist", (ObjectDoesNotExist,), {})

    def __init__(self, **values: Any) -> None:
        self.id = 0
        for name, default in self.fields.items():
            setattr(self, name, values.get(name, default))

    def save(self) -> None:
        """Objects live in memory, so saving is a no-op (kept for Django's shape)."""

    def delete(self) -> None:
        type(self).objects.delete(self)


def reset() -> None:
    """Empties every table (the test runner calls it before each test)."""
    for manager in _MANAGERS:
        manager.rows.clear()
        manager.next_id = 1
