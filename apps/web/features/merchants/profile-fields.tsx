import type { FieldErrors, UseFormRegister } from "react-hook-form";
import { Field, Input } from "@/components/ui/form";
import type { ProfileValues } from "@/lib/schemas";

/** Shared profile inputs. `prefix` lets it sit inside a larger form ("profile.") or stand alone (""). */
export function ProfileFields({
  register,
  errors,
  prefix,
  disabled,
}: {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  register: UseFormRegister<any>;
  errors?: FieldErrors<ProfileValues>;
  prefix: string;
  disabled?: boolean;
}) {
  const r = (name: keyof ProfileValues) => register(`${prefix}${name}`);
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Contact person" error={errors?.contact_person?.message}>
        <Input disabled={disabled} {...r("contact_person")} />
      </Field>
      <Field label="Address" error={errors?.address_line1?.message}>
        <Input disabled={disabled} {...r("address_line1")} />
      </Field>
      <Field label="City" error={errors?.city?.message}>
        <Input disabled={disabled} {...r("city")} />
      </Field>
      <Field label="State" error={errors?.state?.message}>
        <Input disabled={disabled} {...r("state")} />
      </Field>
      <Field label="Pincode" error={errors?.pincode?.message}>
        <Input inputMode="numeric" maxLength={6} disabled={disabled} {...r("pincode")} />
      </Field>
    </div>
  );
}

export const blankProfile = (p?: Partial<Record<keyof ProfileValues, string | null>> | null): ProfileValues => ({
  contact_person: p?.contact_person ?? "",
  address_line1: p?.address_line1 ?? "",
  city: p?.city ?? "",
  state: p?.state ?? "",
  pincode: p?.pincode ?? "",
});
