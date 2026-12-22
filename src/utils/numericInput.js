export function sanitizeDigits(value, maxLength) {
  const digits = String(value ?? "").replace(/[^0-9]/g, "");
  return typeof maxLength === "number" ? digits.slice(0, maxLength) : digits;
}

export function handleNumericInput(setValue, name, maxLength) {
  return (event) => {
    const digits = sanitizeDigits(event.target.value, maxLength);
    setValue((current) => ({ ...current, [name]: digits }));
  };
}
