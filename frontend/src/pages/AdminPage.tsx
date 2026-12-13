import { useState } from "react";
import { api, OrderRecord } from "../api/client";

const STATUSES: OrderRecord["status"][] = ["new", "confirmed", "shipped", "cancelled"];

export function AdminPage() {
  const [token, setToken] = useState("");
  const [orders, setOrders] = useState<OrderRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadOrders = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.adminListOrders(token);
      setOrders(res.orders);
    } catch (err) {
      setOrders(null);
      setError(err instanceof Error ? err.message : "Unauthorized.");
    }
  };

  const handleStatus = async (orderId: string, status: OrderRecord["status"]) => {
    setError(null);
    try {
      const updated = await api.adminUpdateOrder(token, orderId, status);
      setOrders((prev) => (prev ? prev.map((o) => (o.id === orderId ? updated : o)) : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    }
  };

  return (
    <div>
      <h1>Orders Administration</h1>
      <form onSubmit={loadOrders} className="card" style={{ maxWidth: 460, marginBottom: 20 }}>
        <div className="field">
          <label htmlFor="adm-token">Access Token</label>
          <input
            id="adm-token"
            type="password"
            className="input"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            required
          />
        </div>
        {error && <div className="alert alert-danger">{error}</div>}
        <button type="submit" className="btn btn-primary">
          Load Orders
        </button>
      </form>

      {orders && (
        <div className="table-wrapper" role="region" aria-label="Orders list" tabIndex={0}>
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Customer</th>
                <th>Contact</th>
                <th>Items</th>
                <th>Total</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <td><code>{o.id}</code></td>
                  <td>{o.name}</td>
                  <td>
                    <div>{o.phone}</div>
                    <div className="muted" style={{ fontSize: "0.82rem" }}>{o.email}</div>
                  </td>
                  <td>{o.items.map((i) => `${i.name} x${i.qty}`).join(", ")}</td>
                  <td>₹{o.total}</td>
                  <td>
                    <select
                      className="input"
                      aria-label={`Status for ${o.id}`}
                      value={o.status}
                      onChange={(e) => void handleStatus(o.id, e.target.value as OrderRecord["status"])}
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
