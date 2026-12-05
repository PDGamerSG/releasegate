/**
  The ReleaseGate API the browser may call, from NEXT_PUBLIC_RG_API_URL at build time.
  Empty when the variable is unset: features that need the API then hide or fall back.
*/
export const API_URL = process.env.NEXT_PUBLIC_RG_API_URL?.replace(/\/$/, "") ?? "";
