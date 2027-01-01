"""Conservative affine ownership metadata for non-escaping heap vectors."""
from dataclasses import dataclass

@dataclass
class Owner:
    ptr: str
    length: str
    alive: bool = True
    shared: int = 0
    exclusive: bool = False
    element: str = "Int"

@dataclass(frozen=True)
class Borrow:
    owner: Owner
    exclusive: bool

RESOURCE_TYPES={'Handle','Tensor','Buffer','Heap','Borrow'}
RESOURCE_INITIALIZERS={'buffer','heap','move','borrow','borrow_mut'}
