# See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models

# Both sides of the user <-> hidden menu relation share this table.
HIDE_MENU_RELATION = "ir_ui_menu_res_users_rel"


def _non_system_users_domain(model):
    return [("all_group_ids", "not in", model.env.ref("base.group_system").ids)]


class ResUsers(models.Model):
    """
    Custom model to manage user-specific menu visibility.
    """

    _inherit = "res.users"

    hide_menu_ids = fields.Many2many(
        "ir.ui.menu",
        HIDE_MENU_RELATION,
        "res_users_id",
        "ir_ui_menu_id",
        string="Hidden Menus",
        help="Select menu items to be hidden for this user.",
    )
    is_admin = fields.Boolean(
        compute="_compute_get_is_admin",
        help="Indicates whether the user is a Settings administrator.",
    )

    @api.depends("group_ids")
    def _compute_get_is_admin(self):
        """
        Settings administrators can't have hidden menus, so the
        Hide Specific Menu tab is hidden on their form.
        """
        for user in self:
            user.is_admin = bool(user.id) and user._is_system()

    def write(self, vals):
        res = super().write(vals)
        if "hide_menu_ids" in vals:
            # visible menus are cached per user
            self.env.transaction.invalidate_ormcache("default")
        return res


class IrUiMenu(models.Model):
    """
    Custom model to manage menu access restrictions for specific users.
    """

    _inherit = "ir.ui.menu"

    restrict_user_ids = fields.Many2many(
        "res.users",
        HIDE_MENU_RELATION,
        "ir_ui_menu_id",
        "res_users_id",
        string="Restricted Users",
        domain=_non_system_users_domain,
        help="Users who are restricted from accessing this menu.",
    )

    @api.model
    @api.ormcache("frozenset(self.env.user._get_group_ids())", "debug", "self.env.uid")
    def _visible_menu_ids(self, debug=False):
        """Remove the menus hidden for the current user (and their sub-menus)
        from the menus visible for the user's groups.

        The standard result is cached per set of groups, so it must not depend
        on the user: the filtering is done here, in a per-user cache.
        """
        visible_ids = super()._visible_menu_ids(debug)
        user = self.env.user
        hidden_ids = set(user.sudo().hide_menu_ids.ids)
        if not hidden_ids or user._is_system():
            return visible_ids
        menus = self.sudo().browse(visible_ids)
        menus.fetch(["parent_path", "action"])
        result = set()
        for menu in menus:
            path_ids = [int(x) for x in menu.parent_path.split("/") if x]
            if not menu.action or hidden_ids.intersection(path_ids):
                continue
            # keep the menu and its folder ancestors, as the standard does
            result.update(mid for mid in path_ids if mid in visible_ids)
        return frozenset(result)
