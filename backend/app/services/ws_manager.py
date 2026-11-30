"""WebSocket connection manager for live auctions, notifications, and GPS tracking."""

from collections import defaultdict
from typing import Any, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """Thread/async-safe room & user-scoped WebSocket fan-out."""

    def __init__(self) -> None:
        self.listing_rooms: Dict[int, Set[WebSocket]] = defaultdict(set)
        self.shipment_rooms: Dict[int, Set[WebSocket]] = defaultdict(set)
        self.dataset_rooms: Dict[int, Set[WebSocket]] = defaultdict(set)
        self.user_sockets: Dict[int, Set[WebSocket]] = defaultdict(set)

    async def connect_dataset(self, dataset_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.dataset_rooms[dataset_id].add(ws)

    def disconnect_dataset(self, dataset_id: int, ws: WebSocket) -> None:
        self.dataset_rooms[dataset_id].discard(ws)

    async def broadcast_dataset(self, dataset_id: int, payload: Dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.dataset_rooms.get(dataset_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.dataset_rooms[dataset_id].discard(ws)

    async def connect_listing(self, listing_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.listing_rooms[listing_id].add(ws)

    def disconnect_listing(self, listing_id: int, ws: WebSocket) -> None:
        self.listing_rooms[listing_id].discard(ws)

    async def broadcast_listing(self, listing_id: int, payload: Dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.listing_rooms.get(listing_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.listing_rooms[listing_id].discard(ws)

    async def connect_shipment(self, shipment_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.shipment_rooms[shipment_id].add(ws)

    def disconnect_shipment(self, shipment_id: int, ws: WebSocket) -> None:
        self.shipment_rooms[shipment_id].discard(ws)

    async def broadcast_shipment(self, shipment_id: int, payload: Dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.shipment_rooms.get(shipment_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.shipment_rooms[shipment_id].discard(ws)

    async def connect_user(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.user_sockets[user_id].add(ws)

    def disconnect_user(self, user_id: int, ws: WebSocket) -> None:
        self.user_sockets[user_id].discard(ws)

    async def notify_user(self, user_id: int, payload: Dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.user_sockets.get(user_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.user_sockets[user_id].discard(ws)


ws_manager = ConnectionManager()
