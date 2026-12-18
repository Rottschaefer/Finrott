import React from "react";
import styled from "styled-components";

export const MONTH_OPTIONS = [
  { value: "", label: "Sem término" },
  { value: "01", label: "Janeiro" },
  { value: "02", label: "Fevereiro" },
  { value: "03", label: "Março" },
  { value: "04", label: "Abril" },
  { value: "05", label: "Maio" },
  { value: "06", label: "Junho" },
  { value: "07", label: "Julho" },
  { value: "08", label: "Agosto" },
  { value: "09", label: "Setembro" },
  { value: "10", label: "Outubro" },
  { value: "11", label: "Novembro" },
  { value: "12", label: "Dezembro" },
];

const PickerGrid = styled.div`
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr);
  gap: 0.5rem;
  width: 100%;
  min-width: 0;
`;

const PickerSelect = styled.select`
  width: 100%;
  min-width: 0;
  max-width: 100%;
  height: 42px;
  line-height: 38px;
  vertical-align: middle;
  overflow: hidden;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  background-color: var(--bg-surface, #380916);
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath fill='%23EAD7B3' d='M0 0h12L6 8z'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 0.65rem center;
  background-size: 10px 7px;
  border: 2px solid var(--border-beige, #EAD7B3);
  outline: 2px solid var(--pixel-ink, #22050C);
  border-radius: 0px !important;
  box-shadow: inset 2px 2px 0px rgba(0, 0, 0, 0.45);
  padding: 0 1.9rem 0 0.65rem;
  color: var(--text-primary, #F4E6C8);
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 1rem;
  cursor: pointer;
  transition: border-color 0.1s ease, background-color 0.1s ease;

  &::picker-icon {
    display: none;
  }

  &:focus {
    border-color: var(--border-gold, #E5C07B);
    background-color: #4C0D1F;
    box-shadow: 2px 2px 0px var(--pixel-ink, #22050C);
  }

  option {
    background: var(--pixel-ink, #22050C);
    color: var(--text-primary, #F4E6C8);
    padding: 0.5rem;
    font-family: var(--font-pixel-mono, monospace);
  }
`;

export const MonthYearPicker = ({
  idPrefix,
  value = "",
  onChange,
  defaultYear,
  defaultMonth,
}) => {
  const trimmed = String(value ?? "").trim();
  const isValid = /^\d{4}-\d{2}$/.test(trimmed);
  const selectedYear = isValid ? trimmed.slice(0, 4) : "";
  const selectedMonth = isValid ? trimmed.slice(5, 7) : "";

  const now = new Date();
  const currentYear = now.getFullYear();
  const fallbackYear = Number(defaultYear) || currentYear;
  const fallbackMonth = String(
    Number(defaultMonth) || now.getMonth() + 1
  ).padStart(2, "0");

  const minYear = Math.min(fallbackYear, currentYear) - 5;
  const maxYear = Math.max(fallbackYear, currentYear) + 10;
  const yearSet = new Set();
  for (let y = minYear; y <= maxYear; y += 1) {
    yearSet.add(y);
  }
  if (selectedYear) {
    yearSet.add(Number(selectedYear));
  }
  const years = Array.from(yearSet).sort((a, b) => a - b);

  const handleMonthChange = (e) => {
    const nextMonth = e.target.value;
    if (!nextMonth) {
      onChange("");
      return;
    }
    onChange(`${selectedYear || fallbackYear}-${nextMonth}`);
  };

  const handleYearChange = (e) => {
    const nextYear = e.target.value;
    if (!nextYear) {
      onChange("");
      return;
    }
    onChange(`${nextYear}-${selectedMonth || fallbackMonth}`);
  };

  return (
    <PickerGrid>
      <PickerSelect
        id={`${idPrefix}-month`}
        name={`${idPrefix}-month`}
        value={selectedMonth}
        onChange={handleMonthChange}
      >
        {MONTH_OPTIONS.map((opt) => (
          <option key={opt.value || "none"} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </PickerSelect>

      <PickerSelect
        id={`${idPrefix}-year`}
        name={`${idPrefix}-year`}
        aria-label="Ano de término"
        value={selectedYear}
        onChange={handleYearChange}
      >
        <option value="">Ano</option>
        {years.map((yr) => (
          <option key={yr} value={String(yr)}>
            {yr}
          </option>
        ))}
      </PickerSelect>
    </PickerGrid>
  );
};
