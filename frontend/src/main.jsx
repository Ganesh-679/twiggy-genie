import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Compass,
  Sparkles,
  ShoppingBag,
  ReceiptText,
  UserRound,
  LogOut,
  MapPin,
  ChevronDown,
} from "lucide-react";
import { Login, Profile } from "./account";
import { Brand } from "./Brand";
import { Explore } from "./Explore";
import { Cart, Orders } from "./Commerce";
import { request } from "./api";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/fraunces/wght-italic.css";
import "./style.css";
import { GeniePanel } from "./GeniePanel";

const tabs = {
  Explore: Compass,
  Genie: Sparkles,
  Orders: ReceiptText,
  Cart: ShoppingBag,
  Profile: UserRound,
};
function App() {
  const [token, login] = useState(null);
  return token ? (
    <Home token={token} exit={() => login(null)} />
  ) : (
    <Login onToken={login} />
  );
}
const starters = [
  "Veg meals under ₹300",
  "What can you do?",
  "View cart",
  "Track my order",
];

function nextSteps(result) {
  const { action, data } = result;
  if (action === "search_restaurants") {
    const choices = data.restaurants
      .slice(0, 3)
      .map((_, i) => "Show option " + (i + 1));
    const more = data.offset + choices.length < data.total;
    if (choices.length > 1 && result.arguments?.query)
      choices.push("Which is fastest?", "Which is cheapest?");
    if (more) choices.push("Show more");
    return choices.length ? choices : ["How does my budget work?", "View cart"];
  }
  if (action === "get_menu" && data.dishes.length > 1)
    return ["Cheapest", "Fastest", "Least spicy", "View cart"];
  if (action === "get_menu") return ["How do I add to cart?", "View cart"];
  if (
    [
      "view_cart",
      "add_to_cart",
      "swap_item",
      "set_quantity",
      "remove_item",
    ].includes(action)
  )
    return data.items.length
      ? ["Preview order", "How do I change quantity?"]
      : starters;
  if (["place_order", "track_order"].includes(action))
    return ["Track my order", "My orders"];
  if (action === "clarify") return null;
  return [];
}

function Home({ token, exit }) {
  const [page, setPage] = useState("Loading"),
    [error, warn] = useState(""),
    [busy, wait] = useState(false);
  const [profile, setProfile] = useState(),
    [address, setAddress] = useState();
  const [catalog, results] = useState(),
    [query, setQuery] = useState(""),
    [cart, setCart] = useState(),
    [quote, preview] = useState(null),
    [challenge, again] = useState(null);
  const [history, orders] = useState([]),
    [detail, track] = useState(null);
  const [messages, chat] = useState([]),
    [context, remember] = useState(null),
    [input, type] = useState("");
  const [tips, suggest] = useState(starters);
  const [pending, sending] = useState("");
  const lock = useRef(false),
    bottom = useRef();
  const api = (path, method, body) => request(path, token, method, body);
  async function run(task) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    warn("");
    try {
      await task();
    } catch (e) {
      if (e.status === 401) exit();
      else warn(e.message);
    } finally {
      wait(false);
      lock.current = false;
    }
  }
  const [filters, setFilters] = useState({});
  async function browse(q = "", offset = 0, selected = filters) {
    const params = new URLSearchParams({ limit: 12, offset, ...selected });
    if (q.trim()) params.set("query", q.trim());
    const data = await api("search?" + params);
    setFilters(selected);
    results(data);
    setQuery(q);
    setPage("Explore");
  }
  function reset() {
    preview(null);
    again(null);
    remember(null);
    suggest(starters);
  }
  async function load() {
    const optional = (path) =>
      api(path).catch((e) => {
        if (e.status !== 404) throw e;
        return null;
      });
    const [p, a] = await Promise.all([
      optional("profile"),
      optional("profile/address"),
    ]);
    setProfile(p);
    setAddress(a);
    if (!p || !a) {
      setPage("Profile");
      return;
    }
    setCart(await api("cart"));
    await browse("", 0, {});
  }
  useEffect(() => {
    run(load);
  }, []);
  useEffect(() => {
    if (page !== "Genie" || !bottom.current) return;
    const thread = bottom.current.parentElement;
    const latest = bottom.current.previousElementSibling;
    if (latest) {
      const shift =
        latest.getBoundingClientRect().top - thread.getBoundingClientRect().top;
      thread.scrollTop += shift - 8;
    }
  }, [messages, page, pending]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page, quote]);
  function open(tab) {
    run(async () => {
      if (tab === "Cart") {
        setCart(await api("cart"));
        preview(null);
        again(null);
      }
      if (tab === "Orders") {
        const recent = await api("orders");
        orders(recent);
        track(null);
        setPage("Orders");
        if (recent.length) track(await api("orders/" + recent[0].order_id));
        return;
      }
      if (tab === "Explore") return browse(query, catalog?.offset || 0);
      setPage(tab);
    });
  }
  function save(p, a) {
    run(async () => {
      await api("profile", "PUT", p);
      await api("profile/address", "PUT", a);
      reset();
      chat([]);
      type("");
      await load();
    });
  }
  function edit(dish, qty) {
    run(async () => {
      const item =
        qty === undefined
          ? await api("cart/items", "POST", { dish_id: dish })
          : await api(
              "cart/items/" + dish,
              qty ? "PATCH" : "DELETE",
              qty ? { quantity: qty } : undefined,
            );
      reset();
      setCart(item);
    });
  }
  function place() {
    run(async () => {
      const r = await api("orders/place", "POST", {
        confirmation_id: quote.confirmation_id,
        confirmed: true,
        accept_over_budget: quote.cart.over_budget,
        extra_confirmation_id: challenge?.extra_confirmation_id,
      });
      if (r.status === "EXTRA_CONFIRMATION_REQUIRED") {
        again(r);
        return;
      }
      reset();
      setCart({
        items: [],
        total_amount: 0,
        total_quantity: 0,
        budget: profile.budget,
      });
      track(r);
      setPage("Orders");
      orders(await api("orders"));
      track(await api("orders/" + r.order_id));
    });
  }
  function send(message) {
    const text = message.trim();
    if (!text) return;
    run(async () => {
      sending(text);
      type("");
      let result;
      try {
        result = await api("chat", "POST", {
          message: text,
          context_token: context,
        });
      } catch (err) {
        if (err.status === 401) throw err;
        const expired = [400, 409, 410].includes(err.status);
        if (expired) reset();
        const answer = expired
          ? "That selection may be out of date. Check your cart or start a fresh search before continuing."
          : err.status === 429
            ? "Too many requests right now. You can still browse dishes in Explore or check Cart and Orders. Try again later."
            : [502, 503].includes(err.status)
              ? "I couldn’t interpret that just now. Try a dish and a price, or open Explore to filter meals."
              : !err.status || err.status >= 500
                ? "I lost contact with the server. Check Cart and Orders before repeating a request."
                : err.message;
        chat((old) => [...old, text, answer]);
        return;
      } finally {
        sending("");
      }
      chat((old) => [
        ...old,
        text,
        {
          action: result.action,
          reply: result.reply,
          data: ["get_menu", "search_restaurants", "track_order"].includes(
            result.action,
          )
            ? result.data
            : null,
          active: Boolean(result.context_token),
        },
      ]);
      const next = nextSteps(result);
      if (next) suggest(next);
      remember(result.context_token);
      preview(null);
      again(null);
      if (
        [
          "add_to_cart",
          "swap_item",
          "set_quantity",
          "remove_item",
          "view_cart",
          "place_order",
        ].includes(result.action)
      )
        setCart(await api("cart"));
    });
  }

  return (
    <>
      <header className="mast">
        <div className="wrap bar">
          <Brand />
          {address && (
            <button
              className="location"
              disabled={busy}
              onClick={() => open("Profile")}
              aria-label={"Change delivery address in " + address.city}
            >
              <MapPin size={18} />
              <span>{address.city}</span>
              <ChevronDown size={14} />
            </button>
          )}
          <nav aria-label="Main navigation">
            {Object.entries(tabs).map(([name, Icon]) => (
              <button
                key={name}
                disabled={
                  busy || ((!address || !profile) && name !== "Profile")
                }
                aria-current={page === name ? "page" : undefined}
                data-tab={name}
                onClick={() => open(name)}
              >
                <Icon size={19} />
                {name}
                {name === "Cart" && cart?.total_quantity > 0 && (
                  <span className="qty" aria-live="polite">
                    {cart.total_quantity}
                  </span>
                )}
              </button>
            ))}
          </nav>
          <button
            aria-label="Sign out"
            title="Sign out"
            className="exit"
            disabled={busy}
            onClick={() =>
              run(async () => {
                try {
                  await api("auth/logout", "POST");
                } finally {
                  exit();
                }
              })
            }
          >
            <LogOut size={18} />
          </button>
        </div>
      </header>
      {busy && !pending && (
        <div className="progress" role="status" aria-label="Loading" />
      )}
      <main className="wrap shell">
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        {page === "Loading" && (
          <div className="empty">
            {busy ? (
              <>
                <ShoppingBag size={32} />
                Loading your kitchen…
              </>
            ) : (
              <button className="secondary" onClick={() => run(load)}>
                Retry connection
              </button>
            )}
          </div>
        )}
        {page === "Profile" && (
          <Profile {...{ profile, address, save, busy }} />
        )}
        {page === "Explore" && catalog && (
          <Explore
            {...{ address, catalog, query, filters, cart, edit, busy, open }}
            search={(...args) => run(() => browse(...args))}
          />
        )}
        {page === "Genie" && (
          <GeniePanel
            {...{
              profile,
              cart,
              open,
              context,
              address,
              messages,
              input,
              type,
              busy,
              tips,
              pending,
              send,
              bottom,
            }}
            clear={() => {
              remember(null);
              chat([]);
              type("");
              suggest(starters);
            }}
          />
        )}

        {page === "Cart" && cart && (
          <Cart
            {...{
              cart,
              edit,
              busy,
              open,
              quote,
              challenge,
              place,
              reset,
              address,
            }}
            requestPreview={() =>
              run(async () => {
                const q = await api("orders/preview", "POST");
                setCart(q.cart);
                preview(q);
              })
            }
          />
        )}
        {page === "Orders" && (
          <Orders
            {...{ history, detail, open, busy }}
            lookup={(id) => run(async () => track(await api("orders/" + id)))}
            cancel={(id) =>
              run(async () => {
                track(await api("orders/" + id + "/cancel", "POST"));
                orders(await api("orders"));
              })
            }
          />
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
