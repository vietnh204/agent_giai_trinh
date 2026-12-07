"""Schema Pydantic cho mọi bảng DB. SINH TỰ ĐỘNG bởi scripts/gen_table_schemas.py, đừng sửa tay."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AccountLinkRow(BaseModel):
    """Dòng của bảng `account_link`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    account_id: str = Field(...)
    related_account_id: str = Field(...)
    link_type: str = Field(..., description='DEVICE, IP, PAYMENT, DECLARED_RELATION, BUSINESS')
    link_strength: float | None = Field(None)
    first_seen: datetime | None = Field(None)
    last_seen: datetime | None = Field(None)
    shared_device_ids_json: str | None = Field(None)
    shared_ip_count: int | None = Field(None)
    shared_instrument_count: int | None = Field(None)
    trips_together_count: int | None = Field(None)
    trips_together_30d: int | None = Field(None)
    merchant_orders_count: int | None = Field(None)


class AgentSuggestionsRow(BaseModel):
    """Dòng của bảng `agent_suggestions`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    suggestion_id: str = Field(...)
    ticket_id: str = Field(...)
    policy_refs: str = Field(...)
    suggested_flag: str = Field(...)
    confidence: float | None = Field(None)
    source_refs: str = Field(...)
    created_at: datetime | None = Field(None)


class AnalysesRow(BaseModel):
    """Dòng của bảng `analyses`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    analysis_id: str = Field(...)
    case_id: str = Field(...)
    case_version: int = Field(...)
    assessment: str = Field(...)
    mode: str = Field(...)
    created_at: datetime | None = Field(None)
    status: str = Field(...)


class AnalysisResultsRow(BaseModel):
    """Dòng của bảng `analysis_results`."""

    model_config = ConfigDict(extra="forbid")

    case_id: str | None = Field(None)
    result_json: str = Field(...)
    updated_at: datetime | None = Field(None)


class AppEventLogRow(BaseModel):
    """Dòng của bảng `app_event_log`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str | None = Field(None, description='NULL với sự cố toàn nền tảng')
    device_id: str | None = Field(None)
    trip_id: str | None = Field(None)
    event_type: str = Field(..., description='CRASH, API_ERROR, LAG, SYNC, PUSH, ACTION, PLATFORM_INCIDENT')
    client_time: datetime | None = Field(None)
    server_time: datetime | None = Field(None)
    api_latency_ms: int | None = Field(None)
    error_code: str | None = Field(None)
    app_version: str | None = Field(None)
    os_version: str | None = Field(None)
    network_type: str | None = Field(None)
    incident_id: str | None = Field(None)
    incident_scope: str | None = Field(None)
    incident_start: datetime | None = Field(None)
    incident_end: datetime | None = Field(None)


class CabinOccupancySensorRow(BaseModel):
    """Dòng của bảng `cabin_occupancy_sensor`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    plate: str | None = Field(None)
    trip_id: str | None = Field(None)
    observed_at: datetime = Field(...)
    dome_light_on: int | None = Field(None)
    occupancy_detected: int | None = Field(None)
    passenger_count_est: int | None = Field(None)
    seat_sensor_json: str | None = Field(None)
    lat: float | None = Field(None)
    lon: float | None = Field(None)
    source_ref: str | None = Field(None)


class CaseEventsRow(BaseModel):
    """Dòng của bảng `case_events`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    case_id: str = Field(...)
    from_status: str | None = Field(None)
    to_status: str = Field(...)
    actor_ref: str = Field(...)
    note: str = Field(...)
    detail: str = Field(...)
    at: datetime = Field(...)


class CaseTripsRow(BaseModel):
    """Dòng của bảng `case_trips`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    case_id: str = Field(...)
    trip_id: str | None = Field(None)
    order_id: str | None = Field(None)


class CasesRow(BaseModel):
    """Dòng của bảng `cases`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    case_id: str = Field(...)
    trip_id: str = Field(...)
    driver_ref: str = Field(...)
    tenant_id: str = Field(...)
    market: str = Field(...)
    use_case_code: str = Field(...)
    occurred_at: datetime = Field(...)
    flagged_at: datetime = Field(...)
    flag_reason: str = Field(...)
    flag_source: str = Field(...)
    case_version: int = Field(...)
    explanation_version: int = Field(...)
    gps_availability: str = Field(...)
    status: str = Field(...)
    violation_type: str | None = Field(None)
    violation_from: datetime | None = Field(None)
    violation_to: datetime | None = Field(None)
    order_id: str | None = Field(None)
    account_id: str | None = Field(None)


class ChatMessagesRow(BaseModel):
    """Dòng của bảng `chat_messages`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    message_id: str = Field(...)
    session_id: str = Field(...)
    role: str = Field(...)
    content: str = Field(...)
    citations_json: str | None = Field(None)
    created_at: datetime | None = Field(None)


class ChatSessionsRow(BaseModel):
    """Dòng của bảng `chat_sessions`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    session_id: str = Field(...)
    driver_ref: str | None = Field(None)
    case_id: str | None = Field(None)
    tenant_id: str = Field(...)
    market: str = Field(...)
    created_at: datetime | None = Field(None)
    updated_at: datetime | None = Field(None)


class CodSettlementRow(BaseModel):
    """Dòng của bảng `cod_settlement`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    order_id: str = Field(...)
    trip_id: str | None = Field(None)
    driver_ref: str = Field(...)
    cod_expected_amount: float | None = Field(None)
    cod_collected_amount: float | None = Field(None)
    cod_remitted_amount: float | None = Field(None)
    remittance_status: str | None = Field(None)
    collected_at: datetime | None = Field(None)
    remitted_at: datetime | None = Field(None)
    due_at: datetime | None = Field(None)
    source_ref: str | None = Field(None)


class CommunicationLogRow(BaseModel):
    """Dòng của bảng `communication_log`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    trip_id: str | None = Field(None)
    order_id: str | None = Field(None)
    customer_ref: str | None = Field(None)
    channel: Literal['CHAT', 'CALL'] = Field(...)
    direction: Literal['IN', 'OUT'] | None = Field(None)
    via_masked: int | None = Field(None)
    started_at: datetime = Field(...)
    duration_sec: int | None = Field(None)
    answered: int | None = Field(None)
    attempt_no: int | None = Field(None)
    sender_role: str | None = Field(None)
    message_text: str | None = Field(None, description='hoặc bản tóm tắt')
    moderation_flag: str | None = Field(None)
    device_id: str | None = Field(None)


class DeliveryOrderRow(BaseModel):
    """Dòng của bảng `delivery_order`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    order_id: str = Field(...)
    driver_ref: str = Field(...)
    merchant_id: str | None = Field(None)
    event_type: str = Field(..., description='PICKED_UP, DELIVERED, CANCELLED...')
    event_time: datetime = Field(...)
    driver_lat: float | None = Field(None)
    driver_lon: float | None = Field(None)
    address_original: str | None = Field(None)
    address_changed: str | None = Field(None)
    address_changed_at: datetime | None = Field(None)
    otp_result: str | None = Field(None)
    proof_type: str | None = Field(None)
    proof_ref: str | None = Field(None)
    receiver_confirmation: str | None = Field(None)
    handover_time: datetime | None = Field(None)
    package_scan_result: str | None = Field(None)
    refund_status: str | None = Field(None)
    merchant_complaint_ref: str | None = Field(None)
    cod_amount: float | None = Field(None)


class DepotRow(BaseModel):
    """Dòng của bảng `depot`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    depot_id: str = Field(...)
    depot_type: str | None = Field(None)
    city: str | None = Field(None)
    city_name: str | None = Field(None)
    name: str = Field(...)
    lat: float = Field(...)
    lon: float = Field(...)
    operational_status: str | None = Field(None)
    gps_recorded_at: datetime | None = Field(None)
    source_ref: str | None = Field(None)


class DepotRepairOrderRow(BaseModel):
    """Dòng của bảng `depot_repair_order`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    ticket_id: str = Field(...)
    driver_ref: str | None = Field(None)
    plate: str = Field(...)
    depot_id: str | None = Field(None)
    depot_name: str | None = Field(None)
    is_partner: int | None = Field(None)
    depot_lat: float | None = Field(None)
    depot_lon: float | None = Field(None)
    check_in: datetime | None = Field(None)
    check_out: datetime | None = Field(None)
    ticket_created_at: datetime | None = Field(None, description='so với check_in để phát hiện ghi bù')
    repair_items_json: str | None = Field(None)
    can_drive_after: int | None = Field(None)
    cost: float | None = Field(None)
    submitted_by: str | None = Field(None)
    evidence_ref: str | None = Field(None)


class DeviceInfoRow(BaseModel):
    """Dòng của bảng `device_info`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    device_id: str = Field(...)
    driver_ref: str = Field(...)
    observed_at: datetime = Field(..., description='mỗi dòng là một snapshot (battery_level theo thời gian)')
    model: str | None = Field(None)
    os_version: str | None = Field(None)
    app_version: str | None = Field(None)
    battery_level: int | None = Field(None)
    power_saving_mode: int | None = Field(None)
    location_permission: str | None = Field(None)
    background_permission: str | None = Field(None)
    notification_permission: str | None = Field(None)
    network_type: str | None = Field(None)
    last_boot_at: datetime | None = Field(None)
    mock_location: int | None = Field(None)
    rooted: int | None = Field(None)
    attestation_result: str | None = Field(None)
    automation_flag: int | None = Field(None)
    first_seen_at: datetime | None = Field(None)
    linked_account_count: int | None = Field(None)


class DriverGpsPingRow(BaseModel):
    """Dòng của bảng `driver_gps_ping`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    trip_id: str | None = Field(None)
    created_at: datetime = Field(..., description='thời điểm thiết bị tạo ping')
    received_at: datetime | None = Field(None, description='thời điểm server nhận')
    lat: float = Field(...)
    lon: float = Field(...)
    accuracy_m: float | None = Field(None)
    speed: float | None = Field(None)
    heading: float | None = Field(None)
    provider: Literal['GPS', 'WIFI', 'CELL'] | None = Field(None)
    satellite_count: int | None = Field(None)
    is_background: int | None = Field(None)
    is_mock_flag: int | None = Field(None)
    gap_seconds: float | None = Field(None, description='so với ping trước (tính sẵn); distance_to_point tính lúc truy vấn vì phụ thuộc điểm cần so')
    device_id: str | None = Field(None)


class DriverIncentiveProgressRow(BaseModel):
    """Dòng của bảng `driver_incentive_progress`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    campaign_id: str = Field(...)
    campaign_name: str | None = Field(None)
    window_start: datetime | None = Field(None)
    window_end: datetime | None = Field(None)
    target_trips: int | None = Field(None)
    completed_trips: int | None = Field(None)
    bonus_amount: float | None = Field(None)
    achieved_at: datetime | None = Field(None)
    status: str | None = Field(None)
    source_ref: str | None = Field(None)


class DriverStatusLogRow(BaseModel):
    """Dòng của bảng `driver_status_log`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    status: str = Field(..., description='ONLINE, OFFLINE, BUSY, IN_SHIFT')
    from_time: datetime = Field(...)
    to_time: datetime | None = Field(None)
    status_source: str | None = Field(None, description='DRIVER, SESSION_EXPIRED, CRASH, TIMEOUT, SYSTEM')
    app_state: Literal['FOREGROUND', 'BACKGROUND'] | None = Field(None)
    screen_on: int | None = Field(None)
    last_heartbeat_at: datetime | None = Field(None)
    heartbeat_gap_sec: int | None = Field(None)
    shift_id: str | None = Field(None)
    queue_id: str | None = Field(None)
    queue_zone: str | None = Field(None)
    device_id: str | None = Field(None)


class EvidenceRow(BaseModel):
    """Dòng của bảng `evidence`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    evidence_id: str = Field(...)
    case_id: str = Field(...)
    uploader_role: str = Field(...)
    mime_type: str = Field(...)
    size_bytes: int = Field(...)
    sha256: str = Field(...)
    storage_ref: str = Field(...)
    uploaded_at: datetime = Field(...)
    claimed_captured_at: datetime | None = Field(None)


class EvidencesOcrRow(BaseModel):
    """Dòng của bảng `evidences_ocr`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    evidence_id: str = Field(...)
    case_id: str = Field(...)
    status: str = Field(...)
    fields_json: str = Field(...)
    quality_flags_json: str = Field(...)
    error_message: str | None = Field(None)
    source_ref: str | None = Field(None)
    created_at: datetime | None = Field(None)


class ExplanationsRow(BaseModel):
    """Dòng của bảng `explanations`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    explanation_id: str = Field(...)
    case_id: str = Field(...)
    version: int = Field(...)
    submitted_at: datetime = Field(...)
    text: str = Field(...)
    reason_code: str | None = Field(None)
    evidence_ids_json: str | None = Field(None)


class MapContextRow(BaseModel):
    """Dòng của bảng `map_context`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    context_type: str = Field(..., description='TRAFFIC, INCIDENT, ROAD_BAN, WEATHER, SPEED_LIMIT, POI, GEOFENCE')
    area_name: str | None = Field(None)
    polygon_geojson: str | None = Field(None, description='shortcut: lọc theo vùng ở tầng ứng dụng; cần R-tree/SpatiaLite nếu dữ liệu lớn')
    valid_from: datetime | None = Field(None)
    valid_to: datetime | None = Field(None)
    severity: str | None = Field(None)
    source: str | None = Field(None)
    map_version: str | None = Field(None)
    speed_limit_kmh: int | None = Field(None)
    restriction_type: str | None = Field(None)
    accessibility_note: str | None = Field(None)
    gps_quality_zone: int | None = Field(None, description='1 = khu vực GPS kém (hầm, nhà cao tầng)')


class PaymentTransactionRow(BaseModel):
    """Dòng của bảng `payment_transaction`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    txn_id: str = Field(...)
    driver_ref: str | None = Field(None)
    txn_type: str = Field(..., description='PAYMENT, WALLET, CASH, REFUND, BONUS, PROMO')
    amount: float = Field(...)
    currency: str | None = Field(None)
    status: str | None = Field(None)
    method: str | None = Field(None, description='đã băm')
    instrument_hash: str | None = Field(None)
    created_at: datetime = Field(...)
    ref_trip_id: str | None = Field(None)
    counterpart_ref: str | None = Field(None, description='đã ẩn danh')
    refund_reason: str | None = Field(None)
    promo_id: str | None = Field(None)
    gateway_error_code: str | None = Field(None)
    settled_at: datetime | None = Field(None)


class PolicyConfigRow(BaseModel):
    """Dòng của bảng `policy_config`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    policy_id: str = Field(...)
    status: str = Field(...)
    title: str = Field(...)
    version: str = Field(...)
    tenant_id: str = Field(...)
    market: str = Field(...)
    use_case_code: str | None = Field(None)
    clause_id: str = Field(...)
    section: str = Field(...)
    text: str = Field(...)
    document_ref: str | None = Field(None)
    approved_by_ref: str | None = Field(None)
    source_ref: str | None = Field(None)
    synthetic: int | None = Field(None)
    effective_from: datetime = Field(...)
    effective_to: datetime | None = Field(None)
    rule_summary: str | None = Field(None)
    contract_type: str | None = Field(None)
    allow_multi_app: int | None = Field(None)
    wait_time_threshold_sec: int | None = Field(None)
    fee_rules_json: str | None = Field(None)
    promo_rules_json: str | None = Field(None)
    use_case_codes_json: str | None = Field(None)
    stance: str | None = Field(None)


class ReviewerDecisionsRow(BaseModel):
    """Dòng của bảng `reviewer_decisions`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    case_id: str = Field(...)
    reviewer_ref: str = Field(...)
    decision: str = Field(...)
    comment: str = Field(...)
    decided_at: datetime | None = Field(None)


class ReviewsRow(BaseModel):
    """Dòng của bảng `reviews`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    review_id: str = Field(...)
    case_id: str = Field(...)
    analysis_id: str = Field(...)
    reviewer_ref: str = Field(...)
    decision: str = Field(...)
    decided_at: datetime | None = Field(None)


class SupportCaseRow(BaseModel):
    """Dòng của bảng `support_case`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    support_case_id: str = Field(..., description='không đặt tên case_id để khỏi nhầm với cases.case_id (vụ giải trình)')
    case_type: str = Field(..., description='COMPLAINT, SOS, SAFETY, INCIDENT, LOST_ITEM, FEE_REQUEST, COMPENSATION, MANUAL_VERIFY')
    driver_ref: str | None = Field(None)
    trip_id: str | None = Field(None)
    created_at: datetime = Field(...)
    created_by: str | None = Field(None)
    status: str | None = Field(None)
    summary: str | None = Field(None)
    transcript_ref: str | None = Field(None)
    evidence_refs_json: str | None = Field(None)
    outcome: str | None = Field(None)
    handler_note: str | None = Field(None)


class TicketReviewsRow(BaseModel):
    """Dòng của bảng `ticket_reviews`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    review_id: str = Field(...)
    ticket_id: str = Field(...)
    reviewer_ref: str = Field(...)
    decision: str = Field(...)
    reasons: str = Field(...)
    decided_at: datetime | None = Field(None)


class TicketsRow(BaseModel):
    """Dòng của bảng `tickets`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    ticket_id: str = Field(...)
    case_id: str = Field(...)
    driver_ref: str = Field(...)
    status: str = Field(...)
    appeal_text: str = Field(...)
    evidence_ids: str = Field(...)
    decision: str | None = Field(None)
    reviewer_ref: str | None = Field(None)
    created_at: datetime | None = Field(None)
    resolved_at: datetime | None = Field(None)


class TripEventRow(BaseModel):
    """Dòng của bảng `trip_event`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    event_id: str = Field(...)
    driver_ref: str = Field(...)
    trip_id: str | None = Field(None)
    customer_ref: str | None = Field(None, description='đã ẩn danh/băm')
    event_type: str = Field(..., description='CANCEL, PICKUP, STOP, COMPLETE, ROUTE_CHANGE...')
    actor: Literal['DRIVER', 'CUSTOMER', 'SYSTEM'] = Field(...)
    verification: Literal['SYSTEM_VERIFIED', 'DRIVER_ASSERTED'] | None = Field(None)
    event_created_at: datetime = Field(..., description='lúc bấm trên thiết bị')
    event_received_at: datetime | None = Field(None, description='server nhận')
    event_synced_at: datetime | None = Field(None, description='đồng bộ')
    lat: float | None = Field(None)
    lon: float | None = Field(None)
    cancel_by: Literal['DRIVER', 'CUSTOMER', 'SYSTEM'] | None = Field(None)
    cancel_reason_code: str | None = Field(None)
    pickup_lat: float | None = Field(None)
    pickup_lon: float | None = Field(None)
    pickup_address: str | None = Field(None)
    dropoff_lat: float | None = Field(None)
    dropoff_lon: float | None = Field(None)
    dropoff_address: str | None = Field(None)
    service_type: str | None = Field(None)
    wait_started_at: datetime | None = Field(None)
    wait_duration_sec: int | None = Field(None)
    rating: int | None = Field(None)
    case_id: str | None = Field(None)
    source: str | None = Field(None)
    source_ref: str | None = Field(None)


class TripFareRow(BaseModel):
    """Dòng của bảng `trip_fare`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    trip_id: str = Field(...)
    driver_ref: str = Field(...)
    quoted_fare: float | None = Field(None)
    final_fare: float | None = Field(None)
    currency: str | None = Field(None)
    fare_items_json: str | None = Field(None, description='cước cơ bản, quãng đường, thời gian, cầu đường, bến bãi, tip')
    adjustments_json: str | None = Field(None, description='[{reason, at, by}]')
    payment_method: str | None = Field(None)
    receipt_id: str | None = Field(None)


class TripMediaRow(BaseModel):
    """Dòng của bảng `trip_media`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    media_id: str = Field(...)
    trip_id: str | None = Field(None)
    driver_ref: str | None = Field(None)
    media_type: str | None = Field(None)
    uploaded_by: str | None = Field(None)
    uploaded_at: datetime | None = Field(None)
    exif_time: datetime | None = Field(None)
    exif_lat: float | None = Field(None)
    exif_lon: float | None = Field(None)
    device_model: str | None = Field(None)
    file_hash: str | None = Field(None)
    perceptual_hash: str | None = Field(None)
    similar_media_ids_json: str | None = Field(None)
    edit_flag: int | None = Field(None)


class TripOfferRow(BaseModel):
    """Dòng của bảng `trip_offer`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    offer_id: str = Field(...)
    driver_ref: str = Field(...)
    trip_id: str | None = Field(None)
    sent_at: datetime = Field(...)
    delivered_at: datetime | None = Field(None, description='NULL ≠ chưa hiển thị: sent=true chưa chứng minh tài xế đã thấy')
    displayed_at: datetime | None = Field(None)
    responded_at: datetime | None = Field(None)
    response: Literal['ACCEPT', 'REJECT', 'TIMEOUT'] | None = Field(None)
    response_time_ms: int | None = Field(None)
    offer_ttl_sec: int | None = Field(None)
    revoked_at: datetime | None = Field(None)
    expired_at: datetime | None = Field(None)
    price: float | None = Field(None)
    pickup_lat: float | None = Field(None)
    pickup_lon: float | None = Field(None)
    dropoff_lat: float | None = Field(None)
    dropoff_lon: float | None = Field(None)
    distance_to_pickup_m: float | None = Field(None)
    service_type: str | None = Field(None)


class TripRouteRow(BaseModel):
    """Dòng của bảng `trip_route`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    trip_id: str = Field(...)
    driver_ref: str = Field(...)
    actual_polyline: str | None = Field(None)
    actual_distance_m: float | None = Field(None)
    actual_duration_sec: int | None = Field(None)
    alternative_routes_json: str | None = Field(None, description='nhiều tuyến hợp lý: quãng đường, thời gian, đặc điểm')
    eta_series_json: str | None = Field(None)
    deviation_metrics_json: str | None = Field(None, description='tính sẵn: chênh lệch quãng đường, thời gian, đoạn đi vòng')


class TripsRow(BaseModel):
    """Dòng của bảng `trips`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    trip_id: str = Field(...)
    driver_ref: str = Field(...)
    started_at: datetime = Field(...)
    ended_at: datetime | None = Field(None)
    planned_dropoff_lat: float | None = Field(None)
    planned_dropoff_lon: float | None = Field(None)
    recorded_dropoff_lat: float | None = Field(None)
    recorded_dropoff_lon: float | None = Field(None)
    status: str = Field(...)
    source_ref: str = Field(...)


class UsersRow(BaseModel):
    """Dòng của bảng `users`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    user_ref: str = Field(...)
    role: str = Field(...)
    display_name: str = Field(...)
    password_hash: str = Field(...)
    created_at: datetime | None = Field(None)


class VehicleDoorSensorRow(BaseModel):
    """Dòng của bảng `vehicle_door_sensor`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    plate: str | None = Field(None)
    trip_id: str | None = Field(None)
    event_time: datetime = Field(...)
    door_position: str | None = Field(None)
    action: str | None = Field(None)
    duration_sec: float | None = Field(None)
    lat: float | None = Field(None)
    lon: float | None = Field(None)
    vehicle_speed_kmh: float | None = Field(None)
    source_ref: str | None = Field(None)


class VehicleTelemetryRow(BaseModel):
    """Dòng của bảng `vehicle_telemetry`."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(None)
    driver_ref: str = Field(...)
    plate: str | None = Field(None)
    recorded_at: datetime = Field(...)
    lat: float | None = Field(None)
    lon: float | None = Field(None)
    speed_kmh: float | None = Field(None)
    ignition_on: int | None = Field(None)
    odometer_km: float | None = Field(None)
    source_ref: str | None = Field(None)


class ViolationCatalogRow(BaseModel):
    """Dòng của bảng `violation_catalog`."""

    model_config = ConfigDict(extra="forbid")

    violation_type: str | None = Field(None)
    entry_json: str = Field(...)


__all__ = [
    "AccountLinkRow",
    "AgentSuggestionsRow",
    "AnalysesRow",
    "AnalysisResultsRow",
    "AppEventLogRow",
    "CabinOccupancySensorRow",
    "CaseEventsRow",
    "CaseTripsRow",
    "CasesRow",
    "ChatMessagesRow",
    "ChatSessionsRow",
    "CodSettlementRow",
    "CommunicationLogRow",
    "DeliveryOrderRow",
    "DepotRow",
    "DepotRepairOrderRow",
    "DeviceInfoRow",
    "DriverGpsPingRow",
    "DriverIncentiveProgressRow",
    "DriverStatusLogRow",
    "EvidenceRow",
    "EvidencesOcrRow",
    "ExplanationsRow",
    "MapContextRow",
    "PaymentTransactionRow",
    "PolicyConfigRow",
    "ReviewerDecisionsRow",
    "ReviewsRow",
    "SupportCaseRow",
    "TicketReviewsRow",
    "TicketsRow",
    "TripEventRow",
    "TripFareRow",
    "TripMediaRow",
    "TripOfferRow",
    "TripRouteRow",
    "TripsRow",
    "UsersRow",
    "VehicleDoorSensorRow",
    "VehicleTelemetryRow",
    "ViolationCatalogRow",
]
