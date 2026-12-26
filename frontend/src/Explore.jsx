import React, { useRef } from "react";
import {
  Search,
  Leaf,
  Clock,
  IndianRupee,
  Flame,
  LayoutGrid,
  ArrowLeft,
  ArrowRight,
  Sparkles,
  SearchX,
  X,
} from "lucide-react";
import { DishCard } from "./DishCard";
import { Flourish } from "./Brand";

const categories = [
  ["All dishes", null],
  ["Biryani", 4],
  ["Dosa", 3],
  ["Chicken", 20],
  ["Paneer", 35],
  ["Idli", 1],
  ["Noodles", 6],
  ["Fried rice", 7],
  ["Chaat", 9],
  ["Gulab jamun", 8],
];
const filtersList = [
  ["veg_only", true, "Veg only", Leaf],
  ["max_eta", 30, "Within 30 min", Clock],
  ["max_price", 300, "₹300 or less", IndianRupee],
  ["max_spice", 2, "Mild spice", Flame],
];

export function Explore({
  address,
  catalog,
  query,
  filters,
  cart,
  edit,
  busy,
  search,
  open,
}) {
  const listings = useRef(null);
  const changePage = (offset) => {
    search(query, offset, filters).then(() =>
      listings.current?.scrollIntoView({ block: "start" }),
    );
  };
  const clear = () => search("", 0, {});
  return (
    <>
      <section className="banner">
        <div className="cover-art" aria-hidden="true" />
        <Flourish />
        <div className="intro">
          <h1>
            What are you
            <br />
            <em>craving today?</em>
          </h1>
          <form
            className="search"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              search(e.currentTarget.elements.q.value.trim());
            }}
          >
            <Search size={20} />
            <input
              key={query}
              type="search"
              name="q"
              aria-label="Search"
              defaultValue={query}
              placeholder="Search dishes, restaurants or cuisines"
            />
            <button aria-label="Search dishes" disabled={busy}>
              <span>Search</span>
              <ArrowRight size={18} />
            </button>
          </form>
        </div>
      </section>
      <div className="category-rail" role="group" aria-label="Browse by food">
        {categories.map(([name, id]) => {
          const term = id === null ? "" : name;
          return (
            <button
              key={name}
              aria-pressed={query.toLowerCase() === term.toLowerCase()}
              onClick={() => search(term)}
              disabled={busy}
            >
              <span>
                {id === null ? (
                  <LayoutGrid size={28} />
                ) : (
                  <img src={"/plates/" + id + ".webp"} alt="" />
                )}
              </span>
              {name}
            </button>
          );
        })}
      </div>
      <section ref={listings} className="listings">
        <div className="browse-title">
          <div>
            <h2>{query ? "Results for “" + query + "”" : "Picked for you"}</h2>
            <small aria-live="polite">
              {catalog.total} {catalog.total === 1 ? "dish" : "dishes"} in{" "}
              {address.city} · Illustrative photos
            </small>
          </div>
          <div className="quick" role="group" aria-label="Filter dishes">
            {filtersList.map(([key, value, label, Icon]) => (
              <button
                key={key}
                disabled={busy}
                aria-pressed={key in filters}
                onClick={() => {
                  const next = { ...filters };
                  if (key in next) delete next[key];
                  else next[key] = value;
                  search(query, 0, next);
                }}
              >
                <Icon size={16} />
                {label}
              </button>
            ))}
            {(query || Object.keys(filters).length > 0) && (
              <button className="clear" onClick={clear} disabled={busy}>
                <X size={15} />
                Clear all
              </button>
            )}
          </div>
        </div>
        {!catalog.results.length ? (
          <div className="empty panel">
            <SearchX size={38} />
            <h3>No dishes match those filters</h3>
            <p>
              Try a different dish or let Genie suggest something within your
              budget.
            </p>
            <div className="actions">
              <button disabled={busy} className="secondary" onClick={clear}>
                Clear filters
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => open("Genie")}
              >
                <Sparkles size={18} />
                Ask Genie
              </button>
            </div>
          </div>
        ) : (
          <div className="catalogue">
            {catalog.results.map((dish, i) => (
              <DishCard
                key={dish.dish_id}
                eager={i < 4}
                dish={dish}
                count={
                  cart?.items.find((item) => item.dish_id === dish.dish_id)
                    ?.quantity
                }
                edit={edit}
                busy={busy}
              />
            ))}
          </div>
        )}
        {catalog.total > 12 && (
          <div className="pager row">
            <button
              className="secondary"
              disabled={busy || !catalog.offset}
              onClick={() => changePage(catalog.offset - 12)}
            >
              <ArrowLeft size={16} />
              Previous
            </button>
            <span>
              {Math.floor(catalog.offset / 12) + 1} /{" "}
              {Math.ceil(catalog.total / 12)}
            </span>
            <button
              className="secondary"
              disabled={busy || catalog.offset + 12 >= catalog.total}
              onClick={() => changePage(catalog.offset + 12)}
            >
              Next
              <ArrowRight size={16} />
            </button>
          </div>
        )}
      </section>
    </>
  );
}
