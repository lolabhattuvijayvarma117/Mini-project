/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_CONTACT_EMAIL?: string;
  readonly VITE_OPERATOR_NAME?: string;
  readonly VITE_OPERATOR_ADDRESS?: string;
  readonly VITE_SHOP_OWNER_NAME?: string;
  readonly VITE_SHOP_ADDRESS?: string;
  readonly VITE_GRIEVANCE_CONTACT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
