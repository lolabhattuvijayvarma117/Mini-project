import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, OrderRecord } from "../api/client";
import { useApp } from "../context/AppContext";

export function OrderConfirmationPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useApp();
  const [order, setOrder] = useState<OrderRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api.getOrder(id)
      .then(setOrder)
      .catch((err) => setError(err instanceof Error ? err.message : "Order not found."));
  }, [id]);

  return (
    <div className="card" style={{ maxWidth: 640, margin: "0 auto" }}>
      <h1>{t.order.title}</h1>
      {error && <div className="alert alert-danger">{error}</div>}
      {order && (
        <>
          <div className="alert alert-success">
            <strong>{t.order.orderId}:</strong> {order.id} · <strong>{t.order.status}:</strong> {order.status}
          </div>
          <p className="muted">{t.order.notice}</p>
          <div className="table-wrapper" style={{ marginBottom: 16 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t.shop.itemCol}</th>
                  <th>{t.shop.qty}</th>
                  {order.items.some((it) => it.line_total != null) && <th>{t.shop.price}</th>}
                </tr>
              </thead>
              <tbody>
                {order.items.map((it, idx) => (
                  <tr key={it.product_id || `${it.name}-${idx}`}>
                    <td>{it.name}</td>
                    <td>{it.qty}</td>
                    {order.items.some((x) => x.line_total != null) && <td>₹{it.line_total ?? "-"}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ fontSize: "1.1rem", fontWeight: 700, color: "var(--text)" }}>
            {t.order.total}: ₹{order.total}
          </p>
        </>
      )}
      <Link to="/shop" className="btn btn-primary">
        {t.order.backToShop}
      </Link>
    </div>
  );
}
