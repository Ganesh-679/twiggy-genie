import React from "react";
import {
  Sparkles,
  Send,
  RotateCcw,
  Users,
  ArrowUpRight,
  Clock,
  Flame,
  Columns2,
  List,
  MapPin,
  ReceiptText,
  Truck,
  ChevronRight,
  Timer,
  MessagesSquare,
  ShoppingBag,
} from "lucide-react";
import { FoodPhoto, money } from "./DishCard";
import { Mark, Flourish } from "./Brand";
import "./genie.css";

const ideas = [
  [Users, "Dinner for two", "Dinner for two under ₹600"],
  [Timer, "In a hurry", "Veg meals within 30 minutes"],
  [MessagesSquare, "Compare dishes", "Dosa or idli?"],
  [ShoppingBag, "My delivery", "Track my order"],
];

function Basket({ profile, cart, open, busy, address }) {
  if (!cart) return null;
  const budget = cart.budget ?? profile.budget;
  const left = budget - cart.total_amount;
  return (
    <aside className="gg-basket" aria-label="Shopping summary">
      <div className="gg-place">
        <MapPin size={17} />
        {address.city}
      </div>
      <div className="gg-between">
        <h2>Your cart</h2>
        <ShoppingBag size={20} />
      </div>
      {cart.items.length ? (
        cart.items.map((d) => (
          <div className="gg-line" key={d.dish_id}>
            <span className="gg-mini">
              <FoodPhoto name={d.dish_name} />
            </span>
            <span>
              {d.quantity} × {d.dish_name}
              <small>{d.restaurant_name}</small>
              {d.blocked_reason && (
                <small role="alert">{d.blocked_reason}</small>
              )}
            </span>
            <strong>{money(d.quantity * d.unit_price)}</strong>
          </div>
        ))
      ) : (
        <p>Add a dish from a menu to see your total here.</p>
      )}
      <div className="gg-between gg-total" aria-live="polite">
        <strong>Total</strong>
        <strong>{money(cart.total_amount)}</strong>
      </div>
      {budget > 0 && (
        <div className={left < 0 ? "gg-over" : ""}>
          <progress
            aria-label="Saved budget used"
            value={Math.min(cart.total_amount, budget)}
            max={budget}
          />
          <div className="gg-between gg-limit">
            <span>
              {money(Math.abs(left))} {left < 0 ? "over" : "left"}
            </span>
            <span>{money(budget)} budget</span>
          </div>
        </div>
      )}
      <button
        className="gg-open"
        disabled={busy}
        onClick={() => open(cart.items.length ? "Cart" : "Explore")}
      >
        {cart.items.length ? "Review cart" : "Explore dishes"}{" "}
        <ChevronRight size={16} />
      </button>
      <button
        className="gg-orders"
        disabled={busy}
        onClick={() => open("Orders")}
      >
        <ReceiptText size={16} />
        My orders
      </button>
    </aside>
  );
}

function Reply({ message, send, enabled }) {
  const [compare, toggle] = React.useState(false);
  const { data, reply, active, action } = message;
  const menu = Array.isArray(data?.dishes);
  const rows = menu ? data.dishes : data?.restaurants;
  if (!rows?.length || !reply?.includes("\n1. ")) {
    const order = action === "track_order";
    const preview = action === "preview_order";
    return (
      <div className={"gg-answer" + (preview || order ? " gg-receipt" : "")}>
        {preview && (
          <strong>
            <ReceiptText size={17} />
            Review before confirming
          </strong>
        )}
        {order && (
          <strong>
            <Truck size={17} />
            Order update
          </strong>
        )}
        {reply || String(message)}
        {order && !!data?.timeline?.length && (
          <ol className="gg-timeline" aria-label="Reported order history">
            {data.timeline.map(({ status, created_at }, i) => (
              <li key={i}>
                {status.toLowerCase().replaceAll("_", " ")}
                <time dateTime={created_at}>
                  {new Date(created_at).toLocaleTimeString("en-IN", {
                    hour: "numeric",
                    minute: "2-digit",
                  })}
                </time>
              </li>
            ))}
          </ol>
        )}
      </div>
    );
  }
  const portions = data.portions || 1;
  const title = reply.split("\n1. ")[0];
  const footer = reply
    .split("\n")
    .slice(title.split("\n").length)
    .filter((line) => !/^\d+\. |^Listed allergens:|^Say “add/.test(line));
  const items = rows.slice(0, menu ? 5 : 3).map((row, i) => {
    const dish = menu ? row : row.example;
    return {
      row,
      i,
      name: menu ? row.dish_name : dish?.name,
      diet: menu ? dish.veg_type : dish?.diet,
      spice: menu ? dish.spice_level : dish?.spice,
      price: dish?.price ?? row.minimum_price,
      eta: dish?.eta_minutes ?? dish?.eta ?? row.fastest_eta,
      allergens: dish?.allergens || [],
      exact:
        !!dish && dish.price != null && (dish.eta_minutes ?? dish.eta) != null,
    };
  });
  const comparable = items.length > 1 && items.every((d) => d.exact);
  const best = (key) => Math.min(...items.map((d) => d[key]));
  const choose = ({ row, name, i }) =>
    enabled &&
    active && (
      <div className="gg-actions">
        {menu && portions > 1 && (
          <button
            className="gg-group"
            aria-label={`Add ${portions} portions of ${name} for ${money(row.price * portions)}`}
            onClick={() => send(`Add ${portions} portions of ${row.dish_id}`)}
          >
            + Add {portions} · {money(row.price * portions)}
          </button>
        )}
        <button
          aria-label={menu ? "Add one " + name : "Menu for " + row.name}
          onClick={() =>
            send(menu ? "Add " + row.dish_id : "Show option " + (i + 1))
          }
        >
          {menu
            ? portions > 1
              ? `+ Add 1 · ${money(row.price)}`
              : "+ Add 1"
            : "Menu ↗"}
        </button>
      </div>
    );
  const label = (d) => (
    <div className="gg-label">
      {menu && data.pick_id === d.row.dish_id && (
        <span className="gg-pick">
          <Sparkles size={13} />
          Genie’s pick
        </span>
      )}
      <strong>
        {d.i + 1}. {menu ? d.name : d.row.name}
      </strong>
      {!menu && d.name && <div>{d.name}</div>}
      {!!d.allergens.length && (
        <small className="gg-allergy">
          Listed allergens · {d.allergens.join(", ")}
        </small>
      )}
    </div>
  );
  return (
    <div className="gg-results">
      <div className="gg-heading">{title}</div>
      {menu && enabled && active && (
        <div className="gg-personal">
          <button onClick={() => send("Pick for me")}>
            <Sparkles size={15} />
            Pick for me
          </button>
          <button onClick={() => send("Try something new")}>
            Try something new
          </button>
          <small>
            Uses your cart budget and up to 20 recent delivered orders.
          </small>
        </div>
      )}
      {comparable && (
        <div className="gg-between gg-switch">
          <small>
            {items.length} shown ·{" "}
            {portions > 1 ? portions + " portions" : "Per portion"}
          </small>
          <button aria-pressed={compare} onClick={() => toggle(!compare)}>
            {compare ? <List size={15} /> : <Columns2 size={15} />}
            {compare ? "Cards" : "Compare"}
          </button>
        </div>
      )}
      {compare ? (
        <div className="gg-grid">
          <table>
            <caption>
              Lowest price and shortest ETA among these options are highlighted.
            </caption>
            <thead>
              <tr>
                <th>Option</th>
                <th>Price</th>
                <th>ETA</th>
                <th>Spice</th>
              </tr>
            </thead>
            <tbody>
              {items.map((d) => (
                <tr key={d.i}>
                  <th scope="row">
                    {label(d)}
                    <small>{d.diet}</small>
                    {choose(d)}
                  </th>
                  <td>
                    <span className={d.price === best("price") ? "gg-win" : ""}>
                      {money(d.price * portions)}
                    </span>
                  </td>
                  <td>
                    <span className={d.eta === best("eta") ? "gg-win" : ""}>
                      {d.eta} min
                    </span>
                  </td>
                  <td>{d.spice == null ? "—" : d.spice + "/5"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        items.map((d) => (
          <div className="gg-item" key={d.i}>
            <span className="gg-thumb" aria-hidden="true">
              <FoodPhoto name={d.name} />
            </span>
            <div className="gg-info">
              {label(d)}
              <div className="gg-meta">
                {d.diet && (
                  <span className={d.diet === "veg" ? "gg-veg" : ""}>
                    {d.diet === "nonveg" ? "Non-veg" : d.diet}
                  </span>
                )}
                <span>
                  <Clock size={13} />
                  {!d.exact && "Fastest "}
                  {d.eta} min
                </span>
                {d.spice != null && (
                  <span>
                    <Flame size={13} />
                    Spice {d.spice}/5
                  </span>
                )}
              </div>
            </div>
            <div className="gg-price">
              {portions > 1 && (
                <small>
                  {portions} × {money(d.price)}
                </small>
              )}
              <strong>
                {!d.exact && "From "}
                {money(d.price * portions)}
              </strong>
              {choose(d)}
            </div>
          </div>
        ))
      )}
      {footer.map((line, i) => (
        <small key={i}>{line}</small>
      ))}
    </div>
  );
}

export function GeniePanel({
  address,
  profile,
  cart,
  open,
  context,
  messages,
  input,
  type,
  busy,
  tips,
  pending,
  send,
  bottom,
  clear,
}) {
  const editor = React.useRef(null);
  React.useLayoutEffect(() => {
    const field = editor.current;
    field.style.height = "auto";
    field.style.height = Math.min(field.scrollHeight, 108) + "px";
  }, [input]);
  const fresh = !messages.length && !pending;
  const options = tips.filter(
    (t) =>
      !/^Show option/.test(t) ||
      !messages.at(-1)?.active ||
      !messages.at(-1)?.reply?.includes("\n1. "),
  );
  return (
    <div className="genie-layout">
      <section className="gg">
        <div className="gg-top">
          <span>
            <Mark size={32} />
          </span>
          <div>
            <b>Ask Genie</b>
            <small>{address.city} · Food &amp; delivery</small>
          </div>
          <button onClick={clear} disabled={busy}>
            <RotateCcw size={15} />
            New chat
          </button>
        </div>
        {fresh ? (
          <>
            <div className="gg-hero">
              <div>
                Let’s find your <em>next meal.</em>
                <Flourish />
              </div>
              <p>
                Tell me what you’re craving, how much you’d like to spend or
                when you need it.
              </p>
            </div>
            <div className="gg-ideas">
              {ideas.map(([Icon, title, text]) => (
                <button key={title} onClick={() => send(text)} disabled={busy}>
                  <Icon size={19} />
                  <div>
                    <strong>{title}</strong>
                    <small>{text}</small>
                  </div>
                  <ArrowUpRight size={16} />
                </button>
              ))}
            </div>
          </>
        ) : (
          <div className="gg-thread" role="log" aria-label="Conversation">
            {messages.map((m, i) =>
              i % 2 ? (
                <Reply
                  key={i}
                  message={m}
                  enabled={!!context && !busy && i === messages.length - 1}
                  send={send}
                />
              ) : (
                <div key={i} className="gg-user">
                  {m}
                </div>
              ),
            )}
            {pending && (
              <>
                <div className="gg-user">{pending}</div>
                <div className="gg-answer" role="status">
                  <span className="gg-dots" aria-hidden="true">
                    <i />
                    <i />
                    <i />
                  </span>{" "}
                  Checking your request…
                </div>
              </>
            )}
            <div ref={bottom} />
          </div>
        )}
        {!fresh && !pending && !!options.length && (
          <div className="gg-tips">
            {options.map((t) => (
              <button key={t} onClick={() => send(t)} disabled={busy}>
                {t}
              </button>
            ))}
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!busy) send(input);
          }}
        >
          <textarea
            ref={editor}
            rows="1"
            aria-label="Message Genie"
            maxLength={2000}
            placeholder="Ask about food or orders…"
            value={input}
            onChange={(e) => type(e.target.value)}
            disabled={busy}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form.requestSubmit();
              }
            }}
          />
          <button disabled={busy || !input.trim()} aria-label="Send">
            <Send size={18} />
          </button>
        </form>
        <small className="gg-note">
          Chat can edit your cart. You confirm before ordering. Photos are
          illustrative.
        </small>
      </section>
      <Basket {...{ profile, cart, open, busy, address }} />
    </div>
  );
}
