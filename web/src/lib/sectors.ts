import type { Choice } from "./api";

/** Top level of the NAICS industry list. */
export const SECTORS: Omit<Choice, "count">[] = [
  { value: "54", label: "Professional, scientific and IT services" },
  { value: "51", label: "Information, software and data" },
  { value: "56", label: "Administrative, security and facilities support" },
  { value: "23", label: "Construction" },
  { value: "31", label: "Manufacturing: food, textiles, apparel" },
  { value: "32", label: "Manufacturing: chemicals, paper, plastics" },
  { value: "33", label: "Manufacturing: metal, machinery, electronics" },
  { value: "42", label: "Wholesale trade" },
  { value: "44", label: "Retail: vehicles, food, building supplies" },
  { value: "45", label: "Retail: general and other goods" },
  { value: "48", label: "Transportation" },
  { value: "49", label: "Postal, courier and warehousing" },
  { value: "61", label: "Education and training" },
  { value: "62", label: "Health care and social assistance" },
  { value: "72", label: "Lodging and food services" },
  { value: "81", label: "Repair, maintenance and personal services" },
  { value: "53", label: "Real estate, rental and leasing" },
  { value: "52", label: "Finance and insurance" },
  { value: "22", label: "Utilities" },
  { value: "71", label: "Arts, entertainment and recreation" },
  { value: "11", label: "Agriculture, forestry and fishing" },
  { value: "21", label: "Mining, oil and gas" },
  { value: "92", label: "Public administration" },
];
