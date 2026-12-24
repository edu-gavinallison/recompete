import { useQuery } from "@tanstack/react-query";
import { get, type Profile } from "./api";

export const EMPTY: Profile = {
  name: "",
  summary: "",
  keywords: [],
  exclude: [],
  naics: [],
  statuses: [],
  states: [],
  min_value: null,
  max_value: null,
};

export const useProfile = () =>
  useQuery({ queryKey: ["profile"], queryFn: () => get<Profile | null>("/api/profile") });

export const useIndustries = () =>
  useQuery({
    queryKey: ["industries"],
    queryFn: () => get<Record<string, string>>("/api/industries"),
    staleTime: Number.POSITIVE_INFINITY,
  });

export const STATUSES: [id: string, label: string][] = [
  ["small", "Small business"],
  ["8a", "8(a)"],
  ["hubzone", "HUBZone"],
  ["sdvosb", "Service-disabled veteran-owned"],
  ["vosb", "Veteran-owned"],
  ["wosb", "Woman-owned"],
  ["edwosb", "Economically disadvantaged woman-owned"],
  ["native", "Native American-owned"],
  ["large", "Not a small business"],
];

export const statusLabel = (id: string) => STATUSES.find(([key]) => key === id)?.[1] ?? id;

const NAMES =
  "AL Alabama,AK Alaska,AZ Arizona,AR Arkansas,CA California,CO Colorado,CT Connecticut,DE Delaware," +
  "DC District of Columbia,FL Florida,GA Georgia,HI Hawaii,ID Idaho,IL Illinois,IN Indiana,IA Iowa," +
  "KS Kansas,KY Kentucky,LA Louisiana,ME Maine,MD Maryland,MA Massachusetts,MI Michigan,MN Minnesota," +
  "MS Mississippi,MO Missouri,MT Montana,NE Nebraska,NV Nevada,NH New Hampshire,NJ New Jersey," +
  "NM New Mexico,NY New York,NC North Carolina,ND North Dakota,OH Ohio,OK Oklahoma,OR Oregon," +
  "PA Pennsylvania,RI Rhode Island,SC South Carolina,SD South Dakota,TN Tennessee,TX Texas,UT Utah," +
  "VT Vermont,VA Virginia,WA Washington,WV West Virginia,WI Wisconsin,WY Wyoming,PR Puerto Rico," +
  "GU Guam,VI U.S. Virgin Islands,AS American Samoa,MP Northern Mariana Islands";

export const STATES = NAMES.split(",").map((s) => ({ value: s.slice(0, 2), label: s.slice(3) }));

export const stateName = (code: string) => STATES.find((s) => s.value === code)?.label ?? code;
