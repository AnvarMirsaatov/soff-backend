from fastapi import APIRouter, UploadFile, File, status
from app.schemas import ImageUploadResponse
from app.utils import save_uploaded_image

router = APIRouter(prefix="/api/v1/upload", tags=["Upload"])


@router.post("/image", response_model=ImageUploadResponse, status_code=status.HTTP_201_CREATED, summary="Rasm yuklash")
async def upload_image(file: UploadFile = File(..., description="Yuklanadigan rasm fayli")):
    """
    Rasm faylini (JPG, JPEG, PNG, WEBP) qabul qiladi, unikal nom berib `files/` papkasiga saqlaydi
    va tayyor URL manzilini (`/files/<filename>`) qaytaradi.
    """
    image_url, unique_filename = await save_uploaded_image(file)
    return ImageUploadResponse(url=image_url, filename=unique_filename)
