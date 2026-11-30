from datetime import date
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.mysql import get_adace_db
from app.models.adace import Seller, Campaign, CampaignMetric, CampaignOptimizer, SellerCommunicationManagement
from app.schemas.seller import (
    SellerOverviewResponse,
    SellerGuardrailsSchema,
    CommunicationSettingsSchema,
    CampaignOverviewSchema,
    CampaignMetricSummarySchema,
)

router = APIRouter()


@router.get(
    "/{seller_id}/overview",
    response_model=SellerOverviewResponse,
    summary="Fetch Seller Overview, Guardrails & Campaigns",
    description=(
        "Retrieves the seller's configured guardrail limits, communication approval flags (HITL requirement), "
        "and active campaigns with optimizer DNT flags and recent metrics."
    ),
)
async def get_seller_overview(
    seller_id: int,
    db: AsyncSession = Depends(get_adace_db),
) -> SellerOverviewResponse:
    # Query seller with joined eager loading for related entities
    stmt = (
        select(Seller)
        .where(Seller.id == seller_id)
        .options(
            selectinload(Seller.communication),
            selectinload(Seller.campaigns).selectinload(Campaign.optimizer),
            selectinload(Seller.campaigns).selectinload(Campaign.metrics),
        )
    )

    result = await db.execute(stmt)
    seller = result.scalar_one_or_none()

    if not seller:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Seller with ID {seller_id} not found in AdAce database",
        )

    # 1. Map Guardrails with safe coercion of integer/string status from real MariaDB
    raw_status = seller.status
    if raw_status == 1 or raw_status == "1" or raw_status is True:
        coerced_status = "active"
    elif raw_status == 0 or raw_status == "0" or raw_status is False:
        coerced_status = "inactive"
    elif raw_status is None:
        coerced_status = "active"
    else:
        coerced_status = str(raw_status)

    guardrails = SellerGuardrailsSchema(
        max_bid_cap=seller.max_bid_cap if seller.max_bid_cap is not None else Decimal("50.00"),
        max_budget_cap=seller.max_budget_cap if seller.max_budget_cap is not None else Decimal("2000.00"),
        neg_key_max_no_orders=seller.neg_key_max_no_orders if seller.neg_key_max_no_orders is not None else 10,
        activated=bool(seller.activated) if seller.activated is not None else True,
        status=coerced_status,
    )

    # 2. Map Communication Settings (HITL gate check)
    comm_settings: Optional[CommunicationSettingsSchema] = None
    if seller.communication:
        comm = seller.communication
        increase_opt = comm.increase_budget_option if comm.increase_budget_option is not None else 2
        requires_hitl = increase_opt == 2
        comm_settings = CommunicationSettingsSchema(
            seller_id=seller.id,
            day_parting_option=comm.day_parting_option if comm.day_parting_option is not None else 1,
            increase_budget_option=increase_opt,
            requires_hitl_approval=requires_hitl,
        )

    # 3. Map Campaigns and Latest Performance Metrics
    campaign_list: List[CampaignOverviewSchema] = []
    for camp in seller.campaigns:
        optimizer = camp.optimizer
        dnt = bool(optimizer.dnt) if (optimizer and optimizer.dnt is not None) else False
        budget_rule = optimizer.budget_rule if (optimizer and optimizer.budget_rule) else None
        target_acos = optimizer.target_acos if (optimizer and optimizer.target_acos is not None) else None

        raw_state = camp.state
        if raw_state == 1 or raw_state == "1" or raw_state is True:
            camp_state = "enabled"
        elif raw_state == 0 or raw_state == "0" or raw_state is False:
            camp_state = "paused"
        elif raw_state is None:
            camp_state = "enabled"
        else:
            camp_state = str(raw_state)

        raw_camp_status = getattr(camp, "status", None)
        if raw_camp_status == 1 or raw_camp_status == "1" or raw_camp_status is True:
            camp_status = "active"
        elif raw_camp_status == 0 or raw_camp_status == "0" or raw_camp_status is False:
            camp_status = "inactive"
        elif raw_camp_status is None:
            camp_status = "active"
        else:
            camp_status = str(raw_camp_status)

        recent_metric: Optional[CampaignMetricSummarySchema] = None
        if camp.metrics:
            # Metrics are ordered desc by status_date
            latest = camp.metrics[0]
            utilization: Optional[float] = None
            camp_budget = camp.budget if camp.budget is not None else Decimal("0.00")
            if camp_budget > Decimal("0.00") and latest.spend is not None:
                utilization = round(float((latest.spend / camp_budget) * 100), 2)

            recent_metric = CampaignMetricSummarySchema(
                status_date=latest.status_date if latest.status_date else date.today(),
                impressions=latest.impressions if latest.impressions is not None else 0,
                clicks=latest.clicks if latest.clicks is not None else 0,
                spend=latest.spend if latest.spend is not None else Decimal("0.00"),
                orders=latest.orders if latest.orders is not None else 0,
                sales=latest.sales if latest.sales is not None else Decimal("0.00"),
                roas=latest.roas if latest.roas is not None else Decimal("0.00"),
                acos=latest.acos if latest.acos is not None else Decimal("0.00"),
                budget_utilization_pct=utilization,
            )

        campaign_list.append(
            CampaignOverviewSchema(
                id=camp.id,
                campaign_name=camp.campaign_name or "",
                campaign_str_id=camp.campaign_str_id or "",
                campaign_type=camp.campaign_type or "sp",
                targeting_type=camp.targeting_type or "manual",
                state=camp_state,
                status=camp_status,
                budget=camp.budget if camp.budget is not None else Decimal("0.00"),
                dnt=dnt,
                budget_rule=budget_rule,
                target_acos=target_acos,
                recent_metric=recent_metric,
            )
        )

    return SellerOverviewResponse(
        seller_id=seller.id,
        seller_name=seller.seller_name or "",
        seller_type=seller.seller_type or "seller",
        account_id=seller.account_id or "",
        profile_id=seller.profile_id or "",
        guardrails=guardrails,
        communication_settings=comm_settings,
        campaigns=campaign_list,
    )
