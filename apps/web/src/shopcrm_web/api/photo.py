"""API фото: GET /photo/{product_id}."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from shopcrm_core.db.models.product import Product
from sqlalchemy import select

from shopcrm_web.services.telegram_photo import TelegramPhotoService

router = APIRouter()


@router.get("/photo/{product_id}")
async def get_product_photo(request: Request, product_id: int):
    """Фото товара (байты). 404, если товар или его фото отсутствуют."""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        product = (
            await session.execute(select(Product).where(Product.id == product_id))
        ).scalar_one_or_none()

    if product is None or not product.image_id:
        raise HTTPException(status_code=404, detail="Photo not found")

    photo_service: TelegramPhotoService = request.app.state.photo_service
    photo = await photo_service.get_photo(product.image_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    content, content_type = photo
    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )
