"""WebSocket endpoints for live auctions, user notifications, and GPS tracking."""

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import decode_access_token
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/listings/{listing_id}")
async def ws_listing_room(websocket: WebSocket, listing_id: int):
    await ws_manager.connect_listing(listing_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_listing(listing_id, websocket)


@router.websocket("/ws/shipments/{shipment_id}")
async def ws_shipment_room(websocket: WebSocket, shipment_id: int):
    await ws_manager.connect_shipment(shipment_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_shipment(shipment_id, websocket)


@router.websocket("/ws/datasets/{dataset_id}")
async def ws_dataset_room(websocket: WebSocket, dataset_id: int):
    await ws_manager.connect_dataset(dataset_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_dataset(dataset_id, websocket)


@router.websocket("/ws/notifications")
async def ws_user_notifications(websocket: WebSocket, token: str = Query(...)):
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        await websocket.close(code=4401)
        return
    user_id = int(payload["sub"])
    await ws_manager.connect_user(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_user(user_id, websocket)
