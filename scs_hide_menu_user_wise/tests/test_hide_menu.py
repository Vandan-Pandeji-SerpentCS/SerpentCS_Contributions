# See LICENSE file for full copyright and licensing details.
from odoo.fields import Command
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHideMenu(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.action = cls.env["ir.actions.act_window"].create(
            {
                "name": "Hide Menu Partners",
                "res_model": "res.partner",
            }
        )
        Menu = cls.env["ir.ui.menu"]
        cls.app = Menu.create({"name": "Hide Menu App"})
        cls.folder = Menu.create({"name": "Folder", "parent_id": cls.app.id})
        cls.leaf = Menu.create(
            {
                "name": "Leaf",
                "parent_id": cls.folder.id,
                "action": f"ir.actions.act_window,{cls.action.id}",
            }
        )
        cls.other_leaf = Menu.create(
            {
                "name": "Other Leaf",
                "parent_id": cls.app.id,
                "action": f"ir.actions.act_window,{cls.action.id}",
            }
        )
        cls.user_a = new_test_user(
            cls.env, login="hide_menu_a", groups="base.group_user"
        )
        cls.user_b = new_test_user(
            cls.env, login="hide_menu_b", groups="base.group_user"
        )
        cls.admin = new_test_user(
            cls.env, login="hide_menu_admin", groups="base.group_system"
        )

    def _visible(self, user):
        return self.env["ir.ui.menu"].with_user(user)._visible_menu_ids(False)

    def _loaded(self, user):
        menus = self.env["ir.ui.menu"].with_user(user).load_menus(False)
        return {key for key in menus if isinstance(key, int)}

    def test_hide_menu_for_user(self):
        self.assertIn(self.leaf.id, self._visible(self.user_a))
        self.user_a.hide_menu_ids = [Command.link(self.leaf.id)]
        visible = self._visible(self.user_a)
        self.assertNotIn(self.leaf.id, visible)
        # the folder has no other visible sub-menu: it disappears too
        self.assertNotIn(self.folder.id, visible)
        self.assertIn(self.other_leaf.id, visible)
        self.assertNotIn(self.leaf.id, self._loaded(self.user_a))
        # both sides of the relation are the same data
        self.assertEqual(self.leaf.restrict_user_ids, self.user_a)

    def test_hide_parent_hides_children(self):
        self.user_a.hide_menu_ids = [Command.link(self.folder.id)]
        visible = self._visible(self.user_a)
        self.assertNotIn(self.folder.id, visible)
        self.assertNotIn(self.leaf.id, visible)
        self.assertIn(self.app.id, visible)

    def test_no_leak_to_users_with_same_groups(self):
        self.user_a.hide_menu_ids = [Command.link(self.leaf.id)]
        # user A fills the menu caches first
        self.assertNotIn(self.leaf.id, self._visible(self.user_a))
        self.assertNotIn(self.leaf.id, self._loaded(self.user_a))
        self.assertIn(self.leaf.id, self._visible(self.user_b))
        self.assertIn(self.leaf.id, self._loaded(self.user_b))

    def test_unhide_last_menu(self):
        self.user_a.hide_menu_ids = [Command.link(self.leaf.id)]
        self.assertNotIn(self.leaf.id, self._loaded(self.user_a))
        self.user_a.hide_menu_ids = [Command.clear()]
        self.assertIn(self.leaf.id, self._visible(self.user_a))
        self.assertIn(self.leaf.id, self._loaded(self.user_a))

    def test_restrict_from_menu_form(self):
        self.assertIn(self.leaf.id, self._loaded(self.user_a))
        self.leaf.restrict_user_ids = [Command.link(self.user_a.id)]
        self.assertEqual(self.user_a.hide_menu_ids, self.leaf)
        self.assertNotIn(self.leaf.id, self._loaded(self.user_a))
        self.leaf.restrict_user_ids = [Command.clear()]
        self.assertIn(self.leaf.id, self._loaded(self.user_a))

    def test_settings_admin_never_restricted(self):
        self.assertTrue(self.admin.is_admin)
        self.assertFalse(self.user_a.is_admin)
        self.admin.hide_menu_ids = [Command.link(self.leaf.id)]
        self.assertIn(self.leaf.id, self._visible(self.admin))
        users = self.env["res.users"].search(
            self.env["ir.ui.menu"]
            ._fields["restrict_user_ids"]
            ._description_domain(self.env)
        )
        self.assertIn(self.user_a, users)
        self.assertNotIn(self.admin, users)

    def test_unrelated_write_keeps_menus(self):
        self.user_a.hide_menu_ids = [Command.link(self.leaf.id)]
        self.user_a.name = "Renamed"
        self.assertEqual(self.user_a.hide_menu_ids, self.leaf)
        self.assertNotIn(self.leaf.id, self._loaded(self.user_a))


@tagged("post_install", "-at_install")
class TestHideMenuUi(HttpCase):
    def test_user_form_tab(self):
        user = new_test_user(self.env, login="hide_menu_ui", groups="base.group_user")
        self.browser_js(
            "/odoo",
            """
            (async () => {
                const env = odoo.__WOWL_DEBUG__.root.env;
                await env.services.action.doAction({
                    type: "ir.actions.act_window",
                    res_model: "res.users",
                    res_id: %d,
                    views: [[%d, "form"]],
                });
                const until = Date.now() + 20000;
                while (Date.now() < until) {
                    if (document.querySelector(
                        '.o_form_view .o_notebook_headers ' +
                        '.nav-link[name="hide_menu_user_wise"]')) {
                        console.log("test successful");
                        return;
                    }
                    await new Promise((r) => setTimeout(r, 200));
                }
                console.error("Hide Specific Menu tab not found");
            })();
            """
            % (user.id, self.env.ref("base.view_users_form").id),
            "!!odoo.__WOWL_DEBUG__?.root?.env",
            login="admin",
        )
