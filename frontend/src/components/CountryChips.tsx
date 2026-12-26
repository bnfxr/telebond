import type { Country } from "../types";
import { countryColor } from "../lib/countries";

export function CountryChips({
  countries,
  selected,
  onToggle,
  onAll,
}: {
  countries: Country[];
  selected: string[];
  onToggle: (code: string) => void;
  onAll?: () => void;
}) {
  return (
    <div className="chips">
      {countries.map((country) => {
        const active = selected.includes(country.code);
        return (
          <button
            key={country.code}
            type="button"
            className={`chip ${active ? "chip-active" : ""}`}
            aria-pressed={active}
            onClick={() => onToggle(country.code)}
          >
            <span
              className="chip-dot"
              style={{ backgroundColor: countryColor(country.code) }}
            />
            {country.name}
          </button>
        );
      })}
      {onAll ? (
        <button type="button" className="chip chip-ghost" onClick={onAll}>
          All
        </button>
      ) : null}
    </div>
  );
}
