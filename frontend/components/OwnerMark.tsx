// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import { OWNER_ID, OWNER_LINE } from "@/lib/owner";

/** The footer ownership line on every screen. */
export function OwnerMark() {
  return <span className="owner-mark" data-owner={OWNER_ID}>{OWNER_LINE}</span>;
}
