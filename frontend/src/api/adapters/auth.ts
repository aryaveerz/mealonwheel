import type { PickupLocation, UserProfile } from '@/types/domain';
import type { BackendLocation, BackendMe } from './backend-types';
import { asRole } from './common';

export function toUserProfile(raw: BackendMe): UserProfile {
  return {
    id: raw.user_id,
    email: raw.email ?? '',
    display_name: raw.display_name,
    role: asRole(raw.primary_role),
    account_status: raw.account_status === 'ACTIVE' ? 'ACTIVE' : 'SUSPENDED',
    donor_type: raw.donor_profile?.donor_type as UserProfile['donor_type'],
    organization_name:
      raw.ngo?.display_name ?? raw.donor_profile?.business_name ?? raw.display_name,
    ngo_id: raw.ngo?.id,
    recipient_type: raw.ngo?.recipient_type,
  };
}

export function toPickupLocation(raw: BackendLocation): PickupLocation {
  return {
    id: raw.id,
    label: raw.label,
    address_line: raw.address_line_1,
    area_label: raw.locality,
    city: raw.city,
    state: raw.state ?? '',
    postal_code: raw.postal_code,
    lat: raw.latitude ?? 0,
    lng: raw.longitude ?? 0,
  };
}

export function toLocationCreateRequest(loc: Omit<PickupLocation, 'id'>) {
  return {
    label: loc.label,
    address_line_1: loc.address_line,
    locality: loc.area_label,
    city: loc.city,
    state: loc.state || loc.city,
    postal_code: loc.postal_code,
    latitude: loc.lat,
    longitude: loc.lng,
    is_primary: false,
  };
}
