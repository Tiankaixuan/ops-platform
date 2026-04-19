from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from app.database import get_db
from app.models import AssetCache
from app.schemas import AssetCreate, AssetResponse, PaginatedResponse

router = APIRouter(prefix="/api/v1/assets", tags=["assets"])


@router.get("", response_model=PaginatedResponse)
async def list_assets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    site: str = None,
    status: str = None,
    search: str = None,
    db: AsyncSession = Depends(get_db)
):
    query = select(AssetCache)
    count_query = select(func.count(AssetCache.id))

    if site:
        query = query.where(AssetCache.site == site)
        count_query = count_query.where(AssetCache.site == site)
    if status:
        query = query.where(AssetCache.status == status)
        count_query = count_query.where(AssetCache.status == status)
    if search:
        query = query.where(AssetCache.device_name.ilike(f"%{search}%"))
        count_query = count_query.where(AssetCache.device_name.ilike(f"%{search}%"))

    total = (await db.execute(count_query)).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(query.order_by(AssetCache.id.desc()).offset(offset).limit(page_size))
    assets = result.scalars().all()

    return PaginatedResponse(
        items=[AssetResponse.model_validate(a) for a in assets],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )


@router.post("", response_model=AssetResponse, status_code=201)
async def create_asset(data: AssetCreate, db: AsyncSession = Depends(get_db)):
    asset = AssetCache(**data.model_dump())
    db.add(asset)
    await db.flush()
    await db.refresh(asset)
    return asset


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(asset_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AssetCache).where(AssetCache.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(404, "Asset not found")
    return asset


@router.put("/{asset_id}", response_model=AssetResponse)
async def update_asset(asset_id: int, data: AssetCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AssetCache).where(AssetCache.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(404, "Asset not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(asset, k, v)
    await db.flush()
    await db.refresh(asset)
    return asset


@router.delete("/{asset_id}")
async def delete_asset(asset_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AssetCache).where(AssetCache.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(404, "Asset not found")
    await db.delete(asset)
    return {"message": "Asset deleted"}
