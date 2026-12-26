import React from "react";
import { Clock, Star, Utensils, Minus, Plus, Flame } from "lucide-react";

// Match specific dishes before generic names. Keep the asset IDs stable across builds.
const dishes = [
  [0, /grilled chicken bowl/i],
  [1, /idli/i],
  [2, /khichdi/i],
  [3, /dosa/i],
  [5, /paneer (butter masala|curry|masala)/i],
  [6, /noodles/i],
  [8, /gulab jamun/i],
  [9, /sprouts chaat/i],
  [10, /chettinad chicken/i],
  [11, /prawn curry/i],
  [12, /medu vada/i],
  [13, /lemon rice/i],
  [14, /upma/i],
  [15, /paneer tikka salad/i],
  [16, /quinoa salad/i],
  [17, /manchurian/i],
  [18, /aloo paratha/i],
  [19, /bhel puri/i],
  [20, /butter chicken/i],
  [21, /chicken kathi roll/i],
  [22, /chilli paneer/i],
  [23, /chole bhature/i],
  [24, /crab masala/i],
  [25, /dabeli/i],
  [26, /dal makhani/i],
  [27, /egg biryani/i],
  [28, /egg fried rice/i],
  [29, /fish fry/i],
  [30, /fruit custard/i],
  [31, /jeera rice/i],
  [32, /kadai paneer/i],
  [33, /kung pao chicken/i],
  [34, /mutton biryani/i],
  [35, /paneer biryani/i],
  [36, /pani puri/i],
  [37, /pav bhaji/i],
  [38, /peanut chikki/i],
  [39, /rasmalai/i],
  [40, /rogan josh/i],
  [41, /schezwan fried rice/i],
  [42, /vada pav/i],
  [43, /veg dum biryani/i],
  [44, /veg thali/i],
  [45, /chocolate brownie/i],
  [4, /biriy?ani|biryani/i],
  [7, /fried rice/i],
];

export function FoodPhoto({ name, eager = false }) {
  const asset = dishes.find(([, pattern]) => pattern.test(name || ""))?.[0];
  const [failed, setFailed] = React.useState(null);
  return asset == null || failed === asset ? (
    <span className="no-photo">
      <Utensils aria-hidden="true" />
    </span>
  ) : (
    <img
      src={"/plates/" + asset + ".webp"}
      alt=""
      loading={eager ? "eager" : "lazy"}
      onError={() => setFailed(asset)}
    />
  );
}

export const money = (n) => "₹" + Number(n).toLocaleString("en-IN");

export function Stepper({ dish, count, edit, busy }) {
  return (
    <div className="stepper">
      <button
        disabled={busy}
        aria-label={"Decrease " + dish.dish_name}
        onClick={() => edit(dish.dish_id, count - 1)}
      >
        <Minus size={16} />
      </button>
      <span aria-live="polite">{count}</span>
      <button
        disabled={busy || count >= 100}
        aria-label={"Increase " + dish.dish_name}
        onClick={() => edit(dish.dish_id, count + 1)}
      >
        <Plus size={16} />
      </button>
    </div>
  );
}

export function DishCard({ dish, count = 0, edit, busy, eager }) {
  const { dish_name: name, veg_type: diet } = dish;
  return (
    <article className="menuCard">
      <div className="plating">
        <FoodPhoto name={name} eager={eager} />
        <span className="dishRating">
          <Star size={14} fill="currentColor" aria-label="Rating" />
          {dish.dish_rating}
        </span>
        <span className="dishTime">
          <Clock size={14} />
          {dish.eta_minutes} min
        </span>
      </div>
      <div className="dishInfo">
        <div className="dishMeta">
          <span className="dietType" data-diet={diet}>
            <i />
            {diet === "nonveg" ? "Non-veg" : diet}
          </span>
          <span>{dish.cuisine}</span>
          <span className="hot">
            <Flame size={14} />
            Spice {dish.spice_level}/5
          </span>
        </div>
        <h3>{name}</h3>
        <p>{dish.restaurant_name}</p>
        <small className={dish.allergens.length ? "caution" : ""}>
          Listed allergens ·{" "}
          {dish.allergens.map((a) => a.replaceAll("_", " ")).join(", ") ||
            "None listed"}
        </small>
        <div className="row cost">
          <strong>{money(dish.price)}</strong>
          {count ? (
            <Stepper {...{ dish, count, edit, busy }} />
          ) : (
            <button
              className="add"
              aria-label={"Add " + name + " from " + dish.restaurant_name}
              disabled={busy}
              onClick={() => edit(dish.dish_id)}
            >
              Add <Plus size={16} />
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
