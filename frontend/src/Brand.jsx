import React from "react";

export function Mark({ size = 42 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
    >
      <path
        d="M4 31.2c.9-10.3 8.3-17.4 18.4-17.4 10.1 0 17.5 7.1 18.3 17.4H4Z"
        fill="currentColor"
      />
      <path
        d="M2 34h41c-.2 3.8-3.4 6.7-7.1 6.7H9.1C5.4 40.7 2.2 37.8 2 34Z"
        fill="currentColor"
      />
      <path
        d="M20 10.7h4.7"
        stroke="currentColor"
        strokeWidth="4.5"
        strokeLinecap="round"
      />
      <path
        d="M38 2c.9 5.9 2.8 7.9 8.6 8.7-5.8 1-7.7 2.9-8.6 8.6-1-5.7-2.9-7.6-8.6-8.6C35.1 9.9 37 7.9 38 2Z"
        fill="currentColor"
      />
      <path
        d="M14.8 23v1.8m15.2-1.8v1.8m-10.7.1q3.1 3.3 6.1 0"
        stroke="var(--face, white)"
        strokeWidth="2.3"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Brand() {
  return (
    <div className="brand">
      <Mark />
      <span>
        Twiggy <em>Genie</em>
      </span>
    </div>
  );
}

export function Flourish() {
  return (
    <svg
      className="flourish"
      fill="none"
      aria-hidden="true"
      viewBox="0 0 114 80"
    >
      <path
        d="M28 4c1 13 6 18 18 20-12 1-17 7-18 20C26 31 21 25 9 24 21 22 26 17 28 4Z"
        fill="currentColor"
      />
      <path
        d="M54 34c.6 8 4 11 10.5 12C58 47 55 50 54 58c-1-8-4-11-11-12 7-1 10-4 11-12ZM79 6l1.5 6.5L87 14l-6.5 1.5L79 22l-1.5-6.5L71 14l6.5-1.5Z"
        fill="currentColor"
      />
    </svg>
  );
}
