# AI prototyping and development workspaces for non-developers

Create a ready-to-use workspace when an idea needs more than a mockup.

Coder AI Workspaces gives product managers, product designers, and developers a
consistent place to build, preview, test, and inspect AI-assisted prototypes.
The tools run on a Coder-managed Docker host, while the browser provides the
editor, terminal, live preview, and—when needed—a full Linux desktop.

No need to repeat project-by-project setup for SSH access, Linux packages,
browser automation, desktop services, or common language toolchains on every employee’s device. A Coder
administrator prepares the templates once; workspace users choose a profile
and begin with a clean or cloned project.

You can read more about the project in the article [Developer Experience for Non-Developers](https://articles.evgn.link/non-development-tooling-for-ai-and-more/) and check [how I personally use it](https://articles.evgn.link/non-developer-tooling-walkthrough/).

I’m not affiliated with [Coder](https://coder.com). It is just an incredibly designed and well-polished GUI tool that makes managing complex dev environments unobtrusive for non-developers. The backbone of this project is still Docker images that can be used independently or directly with OpenTofu/Terraform. **Just remember that technology is not the point, but the experience and convenience that lowers the entry barrier into the workflow.**

## The experience

1. Create a **Web Prototype**, **Desktop App**, or **Base** workspace.
2. Optionally paste a Git repository URL and choose a project folder. Leave the
   URL blank to start fresh; the folder defaults to `/home/coder`.
3. Open the browser IDE and work with your preferred AI coding assistant.
4. Ask the project to run on `$WORKSPACE_PREVIEW_PORT`, port `3000` by default.
5. Open **Preview** or **Workspace Desktop** from the Coder dashboard.
6. Run tests, inspect failures, and iterate without changing your local setup.
7. Stop the workspace when finished; its project files remain on its persistent
   volume.

The template clones repositories but does not automatically install
dependencies or execute project code. That keeps startup simple and
lets each project or its AI assistant follow the repository's own instructions.

## Who it helps

### Product managers

- Turn a written workflow into a testable prototype before committing
  engineering capacity.
- Validate interaction details and edge cases instead of relying only on static
  screens.
- Share concrete findings and reproducible project state with engineers.

### Product designers

- Move from Figma or a design system to a functioning browser or Tauri
  prototype.
- Inspect responsive behavior, real content, keyboard flow, browser errors, and
  accessibility checks.
- Use an interactive browser or Linux desktop without installing the same stack on a
  personal computer.

### Developers and AI assistants

- Work in the same image, toolchain, filesystem, ports, and desktop services.
- Run Git, builds, tests, debuggers, Playwright, and supported GUI applications
  as in a normal Linux development environment.
- Recreate a workspace from a versioned profile instead of documenting a long
  manual setup checklist.

## What is this project

Treat this project as a bootstrap template for your team and organization. There are basic building blocks tools that can be tricky to refine: interactive desktop with browser, customized terminal prompt, fonts. And a script that builds templates from a profile description merging all features into one. 

Clone or fork this repo and add your own project specific customizations:

* access keys, credentials, VPN tunnels;
* specific versions of necessary dependencies;
* MCP definitions and AI assistant CLI tools;

Create a profile that bundles all features and generate Docker image + Terraform configuration using `assemble.py` script. 

If you want to add something general for others (i.e. specific desktop framework besides Tauri), check the [Contribution](CONTRIBUTION.md) page.

## Included profiles

| Profile       | Use it for                                | Highlights                                               |
| ------------- | ----------------------------------------- | -------------------------------------------------------- |
| Base          | Scripts, code review, services            | Browser IDE, Git, Bun, uv, Linuxbrew, native build tools |
| Web Prototype | Websites and interactive product concepts | Private preview, Playwright, fonts, browser desktop      |
| Desktop App   | Tauri application prototypes              | Wayland desktop, GTK/WebKit, native debugging            |

Advanced AMD GPU variants are available for administrators with a compatible
Linux host. The normal profiles do not require host GPU configuration.

## What “local-like” means

The workspace supports ordinary Git, terminal, build, test, browser automation,
debugging, and selected Linux GUI workflows. It does not provide unrestricted
access to every device or application on the user's computer. Local Chrome and
Figma Desktop can be connected through an explicit, temporary SSH tunnel when
that workflow is needed.

Coder provides generated SSH keys, browser IDEs, private workspace apps,
persistent storage, port discovery, and secret injection. This repository adds
the task-oriented images, desktops, Playwright/Tauri features, preview
convention, and profile assembler.

## Get started

Workspace users need access to a published template. Administrators and
developers should follow the detailed [setup guide](setup.md) to:

- configure a Coder deployment with a Docker host and wildcard app domain;
- validate and assemble a profile;
- build the image and publish its Terraform template;
- configure Git authentication and secret handling;
- verify preview, desktop, Playwright, and GPU behavior.

See [Capabilities and roadmap](CAPABILITIES.md) for the exact current feature
set, researched user needs, and intentionally deferred extensions. Template
authors can start with the [assembler reference](template/README.md).

## License

MIT. See [LICENSE](LICENSE).