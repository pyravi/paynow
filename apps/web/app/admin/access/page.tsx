"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import type { AccessRole, AdminUser, Page, Permission } from "@/types/api";

export default function AccessManagementPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [selectedRoleId, setSelectedRoleId] = useState("");
  const [permissionSelections, setPermissionSelections] = useState<Record<string, string[]>>({});
  const [userRoleSelections, setUserRoleSelections] = useState<Record<string, string[]>>({});
  const roles = useQuery({
    queryKey: ["access-roles"],
    queryFn: () => api<AccessRole[]>("/admin/access/roles"),
    enabled: can(me, "access:manage"),
  });
  const permissions = useQuery({
    queryKey: ["access-permissions"],
    queryFn: () => api<Permission[]>("/admin/access/permissions"),
    enabled: can(me, "access:manage"),
  });
  const users = useQuery({
    queryKey: ["access-admin-users"],
    queryFn: () => api<Page<AdminUser>>("/admin/access/users?page_size=100"),
    enabled: can(me, "access:manage"),
  });
  const selectedRole = roles.data?.find((role) => role.id === selectedRoleId) ?? roles.data?.[0];
  const selectedPermissionCodes = selectedRole
    ? permissionSelections[selectedRole.id] ?? selectedRole.permission_codes
    : [];
  const adminRoles = roles.data?.filter((role) => role.user_type === "ADMIN") ?? [];

  const updatePermissions = useMutation({
    mutationFn: () =>
      api<AccessRole>(`/admin/access/roles/${selectedRole?.id}/permissions`, {
        method: "PUT",
        body: { permission_codes: selectedPermissionCodes },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["access-roles"] }),
  });
  const updateUserRoles = useMutation({
    mutationFn: (userId: string) =>
      api<AdminUser>(`/admin/access/users/${userId}/roles`, {
        method: "PUT",
        body: { role_codes: userRoleSelections[userId] ?? users.data?.items.find((user) => user.id === userId)?.role_codes ?? [] },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["access-admin-users"] }),
  });
  const errors = [roles.error, permissions.error, users.error, updatePermissions.error, updateUserRoles.error].filter(Boolean);

  if (!can(me, "access:manage")) {
    return <p className="text-sm text-muted-foreground">Your role cannot manage access control.</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Roles and permissions</h1>
        <p className="text-sm text-muted-foreground">
          Changes apply on the user’s next request. Super Admin permissions are locked to prevent administrative lockout.
        </p>
      </div>
      {errors[0] && <p role="alert" className="text-sm text-destructive">{errors[0].message}</p>}

      <Card>
        <CardHeader><CardTitle>Role permissions</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <label className="grid max-w-md gap-1 text-sm">
            Select role
            <select
              className="h-10 rounded-md border border-input bg-background px-3"
              value={selectedRole?.id ?? ""}
              onChange={(event) => setSelectedRoleId(event.target.value)}
            >
              {roles.data?.map((role) => <option key={role.id} value={role.id}>{role.name} ({role.user_type})</option>)}
            </select>
          </label>
          {selectedRole && (
            <>
              <p className="text-sm text-muted-foreground">{selectedRole.code}</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {permissions.data?.map((permission) => {
                  const checked = selectedPermissionCodes.includes(permission.code);
                  return (
                    <label key={permission.code} className="flex items-start gap-2 rounded-md border p-3 text-sm">
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={!selectedRole.editable}
                        onChange={(event) => {
                          const next = event.target.checked
                            ? [...selectedPermissionCodes, permission.code]
                            : selectedPermissionCodes.filter((code) => code !== permission.code);
                          setPermissionSelections((current) => ({ ...current, [selectedRole.id]: next }));
                        }}
                      />
                      <span>
                        <span className="block font-medium">{permission.code}</span>
                        <span className="text-muted-foreground">{permission.description}</span>
                      </span>
                    </label>
                  );
                })}
              </div>
              <Button
                disabled={!selectedRole.editable || updatePermissions.isPending}
                onClick={() => updatePermissions.mutate()}
              >
                Save permissions
              </Button>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Admin user roles</CardTitle></CardHeader>
        <CardContent>
          <Table>
            <thead><tr><Th>Admin</Th><Th>Roles</Th><Th>Action</Th></tr></thead>
            <tbody>
              {users.data?.items.map((user) => (
                <tr key={user.id}>
                  <Td>
                    {user.full_name}
                    <div className="text-xs text-muted-foreground">{user.email}{user.is_active ? "" : " · inactive"}</div>
                  </Td>
                  <Td>
                    <select
                      multiple
                      aria-label={`Roles for ${user.email}`}
                      className="min-h-24 min-w-48 rounded-md border border-input bg-background p-2 text-sm"
                      value={userRoleSelections[user.id] ?? user.role_codes}
                      onChange={(event) => setUserRoleSelections((current) => ({
                        ...current,
                        [user.id]: Array.from(event.currentTarget.selectedOptions, (option) => option.value),
                      }))}
                    >
                      {adminRoles.map((role) => (
                        <option key={role.code} value={role.code}>{role.name}</option>
                      ))}
                    </select>
                  </Td>
                  <Td>
                    <Button
                      size="sm"
                      disabled={updateUserRoles.isPending}
                      onClick={() => updateUserRoles.mutate(user.id)}
                    >
                      Save roles
                    </Button>
                  </Td>
                </tr>
              ))}
              {users.data?.items.length === 0 && (
                <tr><Td colSpan={3} className="py-8 text-center text-muted-foreground">No admin users found.</Td></tr>
              )}
            </tbody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
