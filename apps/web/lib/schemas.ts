import { z } from "zod";

const mobile = z.string().regex(/^[6-9]\d{9}$/, "Enter a 10-digit Indian mobile number");
const pincode = z.string().regex(/^\d{6}$/, "Enter a 6-digit pincode").or(z.literal(""));
const optionalText = z.string().max(255);

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(1, "Enter your password"),
});

export const profileSchema = z.object({
  contact_person: optionalText,
  address_line1: optionalText,
  city: z.string().max(100),
  state: z.string().max(100),
  pincode,
});

export const merchantCreateSchema = z.object({
  legal_name: z.string().min(2, "Enter the legal name").max(200),
  trade_name: z.string().max(200),
  email: z.string().email("Enter a valid email"),
  mobile,
  profile: profileSchema,
  owner: z.object({
    full_name: z.string().min(2, "Enter the owner's name").max(200),
    email: z.string().email("Enter a valid email"),
    password: z.string().min(12, "Use at least 12 characters").max(128),
  }),
});

export const merchantEditSchema = z.object({
  legal_name: z.string().min(2).max(200),
  trade_name: z.string().max(200),
  email: z.string().email("Enter a valid email"),
  mobile,
  profile: profileSchema,
});

export type LoginValues = z.infer<typeof loginSchema>;
export type ProfileValues = z.infer<typeof profileSchema>;
export type MerchantCreateValues = z.infer<typeof merchantCreateSchema>;
export type MerchantEditValues = z.infer<typeof merchantEditSchema>;
