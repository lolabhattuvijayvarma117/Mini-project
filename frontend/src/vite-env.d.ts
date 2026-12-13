/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_RETENTION_DAYS?: string;
  readonly VITE_CONTACT_EMAIL?: string;
  readonly VITE_SHOP_OWNER_NAME?: string;
  readonly VITE_SHOP_ADDRESS?: string;
  readonly VITE_GRIEVANCE_CONTACT?: string;
  readonly VITE_SHIPPING_POLICY?: string;
  readonly VITE_CANCELLATION_POLICY?: string;
  readonly VITE_REFUND_POLICY?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
