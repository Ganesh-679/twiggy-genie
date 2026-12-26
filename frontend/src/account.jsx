import React, { useState } from "react";
import {
  SlidersHorizontal,
  ArrowRight,
  Eye,
  EyeOff,
  Mail,
  LockKeyhole,
  UserRound,
  MapPin,
} from "lucide-react";
import { request } from "./api";
import { Brand, Flourish } from "./Brand";
export function Login({ onToken }) {
  const [join, setJoin] = useState(false),
    [show, toggle] = useState(false),
    [busy, wait] = useState(false),
    [error, warn] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    wait(true);
    warn("");
    const { full_name, email, password } = Object.fromEntries(
      new FormData(e.currentTarget),
    );
    try {
      if (join) {
        await request("auth/register", null, "POST", {
          email,
          password,
          full_name,
        });
        setJoin(false);
      }
      const data = await request("auth/login", null, "POST", {
        email,
        password,
      });
      if (!data?.access_token)
        throw Error("Login did not return an access token.");
      onToken(data.access_token);
    } catch (err) {
      warn(err.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="entry">
      <aside className="welcome">
        <Brand />
        <div className="headline">
          Good food.
          <br />
          <em>Less guessing.</em>
          <Flourish />
        </div>
        <div className="cover-art" aria-hidden="true" />
        <div className="caption">
          <MapPin size={15} />
          Hyderabad <span />
          Paneer biryani
        </div>
      </aside>
      <main>
        <form onSubmit={submit} className="auth">
          <div>
            <h1>{join ? "Create account" : "Welcome back"}</h1>
            <p>
              {join
                ? "Save your tastes and find your next meal."
                : "Sign in to discover your next favourite meal."}
            </p>
          </div>
          <div className="switch">
            {["Sign in", "Create account"].map((t, i) => (
              <button
                key={t}
                type="button"
                disabled={busy}
                aria-pressed={join === !!i}
                onClick={() => {
                  setJoin(!!i);
                  warn("");
                }}
              >
                {t}
              </button>
            ))}
          </div>
          {join && (
            <label>
              Full name
              <div className="field">
                <UserRound />
                <input
                  name="full_name"
                  required
                  maxLength="150"
                  autoComplete="name"
                  placeholder="Your full name"
                />
              </div>
            </label>
          )}
          <label>
            Email address
            <div className="field">
              <Mail />
              <input
                type="email"
                name="email"
                autoComplete="email"
                required
                placeholder="you@example.com"
              />
            </div>
          </label>
          <label>
            Password
            <div className="field">
              <LockKeyhole />
              <input
                type={show ? "text" : "password"}
                name="password"
                required
                minLength={join ? 8 : 1}
                autoComplete={join ? "new-password" : "current-password"}
                placeholder={
                  join ? "At least 8 characters" : "Enter your password"
                }
              />
              <button
                type="button"
                aria-label={show ? "Hide password" : "Show password"}
                onClick={() => toggle(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary w-full" disabled={busy}>
            {busy ? "Please wait…" : join ? "Create account" : "Sign in"}{" "}
            <ArrowRight size={18} />
          </button>
          <p className="change-mode">
            {join ? "Already a member?" : "New to Twiggy?"}{" "}
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setJoin(!join);
                warn("");
              }}
            >
              {join ? "Sign in" : "Create an account"}
            </button>
          </p>
        </form>
      </main>
    </div>
  );
}
const cities = ["Hyderabad", "Bengaluru", "Mumbai", "Delhi", "Chennai", "Pune"];
export function Profile({ profile, address, save, busy }) {
  function submit(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const { diet, budget, address_line, city, latitude, longitude } =
      Object.fromEntries(fd);
    save(
      { diet, budget: +budget, allergens: fd.getAll("allergens") },
      { city, address_line, latitude: +latitude, longitude: +longitude },
    );
  }
  return (
    <form className="commerce preferences" onSubmit={submit}>
      <div className="pageTitle">
        <div>
          <small className="kicker">Your profile</small>
          <h1>
            {address && profile ? "Food & delivery" : "Let’s get you set up"}
          </h1>
        </div>
      </div>
      <div className="split">
        <section className="panel">
          <h2>
            <SlidersHorizontal size={20} />
            Food preferences
          </h2>
          <div className="pair">
            <label>
              Diet
              <select name="diet" defaultValue={profile?.diet || ""} required>
                <option value="">Select diet</option>
                {["veg", "nonveg", "eggetarian", "jain"].map((d) => (
                  <option key={d} value={d}>
                    {
                      {
                        veg: "Vegetarian",
                        nonveg: "Non-vegetarian",
                        eggetarian: "Eggetarian",
                        jain: "Jain",
                      }[d]
                    }
                  </option>
                ))}
              </select>
            </label>
            <label>
              Budget (₹)
              <input
                type="number"
                name="budget"
                min="1"
                required
                defaultValue={profile?.budget ?? 500}
              />
            </label>
          </div>
          <fieldset>
            <legend>Exclude listed allergens</legend>
            <div className="allergens">
              {[
                "peanut",
                "dairy",
                "egg",
                "gluten",
                "shellfish",
                "soy",
                "tree_nut",
              ].map((a) => (
                <label key={a}>
                  <input
                    type="checkbox"
                    name="allergens"
                    value={a}
                    defaultChecked={profile?.allergens?.includes(a)}
                  />{" "}
                  {a.replace("_", " ")}
                </label>
              ))}
            </div>
          </fieldset>
          <small>
            We’ll filter by the allergens listed on the menu. Check with the
            restaurant if you have an allergy.
          </small>
        </section>
        <section className="panel">
          <h2>
            <MapPin size={20} />
            Delivery details
          </h2>
          <label>
            Delivery address
            <input
              name="address_line"
              placeholder="House number, street, locality"
              required
              minLength="3"
              defaultValue={address?.address_line}
            />
          </label>
          <label>
            City
            <select name="city" required defaultValue={address?.city || ""}>
              <option value="">Select city</option>
              {cities.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <div className="pair">
            {["latitude", "longitude"].map((k, i) => (
              <label key={k} className="capitalize">
                {k}
                <input
                  name={k}
                  type="number"
                  step="any"
                  min={i ? -180 : -90}
                  max={i ? 180 : 90}
                  required
                  defaultValue={address?.[k]}
                />
              </label>
            ))}
          </div>
          <small>
            Enter coordinates for your delivery address from Maps. These
            determine your delivery estimate.
          </small>
        </section>
      </div>
      <button className="primary" disabled={busy}>
        Save and explore <ArrowRight size={17} />
      </button>
    </form>
  );
}
