import React from "react";
import {
  ArrowRight,
  ArrowLeft,
  ShoppingBag,
  Clock,
  MapPin,
  ReceiptText,
  Check,
  RefreshCw,
  ChevronRight,
  CircleAlert,
  X,
  Utensils,
} from "lucide-react";
import { Stepper, FoodPhoto, money } from "./DishCard";

function Empty({ open, title, body, Icon, busy }) {
  return (
    <section className="panel empty">
      <Icon size={40} />
      <h2>{title}</h2>
      <p>{body}</p>
      <button
        className="primary"
        disabled={busy}
        onClick={() => open("Explore")}
      >
        Explore dishes <ArrowRight size={18} />
      </button>
    </section>
  );
}
function Line({ item, children }) {
  return (
    <div className="line">
      <div className="linePhoto">
        <FoodPhoto name={item.dish_name} />
      </div>
      <div className="lineName">
        <h3>{item.dish_name}</h3>
        <p>{item.restaurant_name}</p>
        <small>
          {item.quantity} × {money(item.unit_price)}
        </small>
        {item.blocked_reason && <p role="alert">{item.blocked_reason}</p>}
      </div>
      {children}
      <strong>{money(item.subtotal ?? item.quantity * item.unit_price)}</strong>
    </div>
  );
}

export function Cart({
  cart,
  edit,
  busy,
  open,
  quote,
  challenge,
  place,
  reset,
  requestPreview,
  address,
}) {
  if (!cart.items.length)
    return (
      <Empty
        {...{ open, busy }}
        Icon={ShoppingBag}
        title="Your cart is empty"
        body="Find something delicious to get started."
      />
    );
  const delivery = quote?.delivery_address || address;
  const blocked = cart.items.some((d) => d.blocked_reason);
  return (
    <section className="commerce">
      <div className="pageTitle">
        <div>
          <small className="kicker">
            {quote ? "Checkout" : "Your selection"}
          </small>
          <h1>{quote ? "Review your order" : "Your cart"}</h1>
        </div>
        <button
          disabled={busy}
          className="text-link"
          onClick={quote ? reset : () => open("Explore")}
        >
          <ArrowLeft size={16} />
          {quote ? "Back to cart" : "Add dishes"}
        </button>
      </div>
      <div className="split">
        <article className="panel">
          <h2>
            <ShoppingBag size={20} />
            {cart.total_quantity} {cart.total_quantity === 1 ? "item" : "items"}
          </h2>
          {cart.items.map((d) => (
            <Line key={d.dish_id} item={d}>
              {!quote && (
                <Stepper dish={d} count={d.quantity} edit={edit} busy={busy} />
              )}
            </Line>
          ))}
        </article>
        <aside className="panel receipt">
          <h2>
            <ReceiptText size={20} />
            Order summary
          </h2>
          <div className="deliver">
            <MapPin size={18} />
            <div>
              <b>Deliver to {delivery.city}</b>
              <p>{delivery.address_line}</p>
            </div>
          </div>
          {quote && (
            <div className="eta">
              <Clock size={17} />
              Estimated delivery in {quote.eta_minutes} min
            </div>
          )}
          {cart.budget != null && (
            <div className="row">
              <p>Saved budget</p>
              <span>{money(cart.budget)}</span>
            </div>
          )}
          <div className="row total">
            <strong>Total</strong>
            <strong>{money(cart.total_amount)}</strong>
          </div>
          {cart.over_budget && (
            <p role="alert">
              <CircleAlert size={18} />
              You’re {money(cart.total_amount - cart.budget)} over your budget.
            </p>
          )}
          {challenge && <p role="alert">{challenge.message}</p>}
          {quote ? (
            <button
              className="primary"
              disabled={busy || blocked}
              onClick={place}
            >
              {challenge
                ? "Confirm again"
                : cart.over_budget
                  ? "Approve over budget and confirm"
                  : "Confirm order"}{" "}
              · {money(cart.total_amount)}
            </button>
          ) : (
            <button
              className="primary"
              disabled={busy || blocked}
              onClick={requestPreview}
            >
              Preview order <ArrowRight size={18} />
            </button>
          )}
          <small>
            {blocked
              ? "Remove unavailable dishes to continue."
              : quote
                ? "Confirm only after reviewing your items and address."
                : "You’ll review the final details before ordering."}
          </small>
        </aside>
      </div>
    </section>
  );
}

const statusName = (status) => status?.toLowerCase().replaceAll("_", " ");
const formatDate = (iso) =>
  new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
function Status({ value }) {
  return (
    <span className="status" data-status={value}>
      {statusName(value)}
    </span>
  );
}
export function Orders({ detail, history, open, busy, lookup, cancel }) {
  if (!history.length && !detail)
    return (
      <Empty
        {...{ open, busy }}
        Icon={Utensils}
        title="No orders yet"
        body="Your order history and delivery updates will appear here."
      />
    );
  return (
    <section className="commerce">
      <div className="pageTitle">
        <div>
          <small className="kicker">Delivery &amp; history</small>
          <h1>Your orders</h1>
        </div>
      </div>
      <div className="split orders">
        <div className="orderList">
          {history.map((o) => {
            const active = detail?.order_id === o.order_id;
            return (
              <button
                className="orderRef panel"
                disabled={busy}
                key={o.order_id}
                onClick={() => lookup(o.order_id)}
                aria-pressed={active}
              >
                <div className="row">
                  <Status value={active ? detail.status : o.status} />
                  <strong>{money(o.total_amount)}</strong>
                </div>
                <div className="row">
                  <div>
                    <b>Order #{o.order_id.slice(0, 8).toUpperCase()}</b>
                    <small>{formatDate(o.created_at)}</small>
                  </div>
                  <ChevronRight size={17} />
                </div>
              </button>
            );
          })}
        </div>
        {detail ? (
          <article className="panel tracking">
            <div className="row">
              <h2>Order details</h2>
              <Status value={detail.status} />
            </div>
            <small className="orderId">{detail.order_id}</small>
            {!!detail.timeline?.length && (
              <ol aria-label="Order progress" className="steps">
                {detail.timeline.map((event, i) => (
                  <li key={event.status + i}>
                    <i>
                      {event.status === "CANCELLED" ? (
                        <X size={14} />
                      ) : (
                        <Check size={14} />
                      )}
                    </i>
                    {statusName(event.status)}
                    <time dateTime={event.created_at}>
                      {new Date(event.created_at).toLocaleTimeString("en-IN", {
                        hour: "numeric",
                        minute: "2-digit",
                      })}
                    </time>
                  </li>
                ))}
              </ol>
            )}
            {detail.eta_minutes != null && (
              <p className="eta">
                <Clock size={16} />
                Original estimate · {detail.eta_minutes} min
              </p>
            )}
            {detail.items?.map((d) => (
              <Line key={d.dish_id} item={d} />
            ))}
            <div className="row total">
              <strong>Total</strong>
              <strong>{money(detail.total_amount)}</strong>
            </div>
            <div className="actions">
              <button
                className="secondary"
                disabled={busy}
                onClick={() => lookup(detail.order_id)}
              >
                <RefreshCw size={15} />
                Refresh status
              </button>
              {detail.can_cancel && (
                <button
                  disabled={busy}
                  className="danger"
                  onClick={() => {
                    if (
                      window.confirm(
                        "Cancel this order for " +
                          money(detail.total_amount) +
                          "?",
                      )
                    )
                      cancel(detail.order_id);
                  }}
                >
                  Cancel order
                </button>
              )}
            </div>
          </article>
        ) : (
          <div className="empty panel">
            <ReceiptText />
            <h3>Choose an order</h3>
            <p>See items, totals and delivery progress.</p>
          </div>
        )}
      </div>
    </section>
  );
}
