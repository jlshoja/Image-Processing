# Complete Codebase Audit, Cleanup, Refactoring & Workflow Optimization

## 1. Your Role

Act as a Senior Software Architect, Python Engineer, and UX-focused Desktop Application Developer.

Your task is to thoroughly inspect, understand, clean up, reorganize, and refactor the existing product image processing application.

The application is currently functional, but its codebase, modules, folder structure, and input/output workflow have become disorganized because it was not originally designed with a modular architecture.

Your goal is to transform it into a clean, modular, maintainable, reliable, and user-friendly application without compromising its existing functionality.

**Important: Do not start modifying the code immediately. First understand the entire application.**

---

## 2. Phase One: Complete Project Audit

Before making any changes:

1. Inspect the entire project directory and its subdirectories.
2. Identify all source files, modules, scripts, configuration files, dependencies, assets, temporary files, and documentation.
3. Understand how the application currently works, from receiving input images to producing final processed images.
4. Trace the complete execution flow and identify dependencies between components.
5. Identify duplicated code, tightly coupled components, unnecessary complexity, inconsistent naming, and potential technical debt.
6. Identify all input, output, temporary, cache, and working directories.
7. Understand how users interact with the application and how processing tasks are executed.

Create a technical overview documenting:

- Current architecture.
- Main components and their responsibilities.
- Image processing workflow.
- Input/output data flow.
- Dependencies and external libraries.
- Existing problems and architectural weaknesses.
- Potential risks during refactoring.

Do not assume how any component works. Verify it by inspecting the actual implementation.

---

## 3. Phase Two: Git Backup and Recovery Point

Before modifying anything:

1. Check the current Git repository status.
2. Identify uncommitted changes, untracked files, and existing branches.
3. Do not overwrite, discard, or remove any existing user changes.
4. Create a dedicated backup branch or Git tag representing the exact pre-refactoring state.
5. Commit all necessary project files to establish a reliable recovery point.
6. Use a descriptive name such as:

   `backup/pre-refactoring-2026-12-24`

7. Verify that the backup commit exists and can be checked out.

If there are uncommitted user changes, preserve them safely before proceeding. Never force-push or rewrite existing Git history.

**This backup is mandatory. Do not begin refactoring until it has been verified.**

---

## 4. Phase Three: Design a New Architecture

Based on your audit, design a modular architecture appropriate for the application's actual functionality.

Do not blindly apply a generic folder structure. Design the architecture around the application's real workflow.

The new architecture should:

- Separate UI, business logic, image processing, file management, configuration, and utilities.
- Give each module a clear and independent responsibility.
- Minimize unnecessary dependencies between modules.
- Avoid duplicated code.
- Use consistent naming conventions.
- Centralize configuration and application settings.
- Separate temporary files from permanent outputs.
- Make future development and feature additions easier.
- Support debugging, testing, and maintenance.

Create a proposed directory tree and briefly explain the purpose of each important directory and module.

**Do not proceed with major structural changes until the proposed architecture and migration plan have been documented.**

---

## 5. Phase Four: Reorganize the Image Processing Workflow

Review the existing image workflow and redesign its folder structure based on actual processing stages.

You have the authority to rename, reorganize, and create directories where necessary.

Consider separating the following stages where appropriate:

- Original input images.
- Images waiting to be processed.
- Intermediate processing files.
- Processed images awaiting review.
- Final approved images.
- Rejected or failed images.
- Temporary files and caches.
- Logs and processing reports.

These are conceptual categories, not mandatory folder names. Determine the best structure based on the actual workflow.

Requirements:

1. Use clear, descriptive, consistent English folder names.
2. Avoid ambiguous names such as `new`, `final2`, `temp2`, or `test`.
3. Make the distinction between original, intermediate, and final images obvious.
4. Ensure the application automatically uses the new directory structure.
5. Update all file paths, configuration references, scripts, and internal dependencies.
6. Avoid hardcoded absolute paths wherever possible.
7. Use centralized path management.
8. Handle missing directories by creating them automatically when appropriate.
9. Prevent accidental overwriting of original images.
10. Handle duplicate filenames safely.

If existing user images or data need to be moved, preserve them and verify their integrity. Do not delete user data during migration.

---

## 6. Phase Five: Project Cleanup

Perform a thorough cleanup of the entire project.

Identify and remove everything that is genuinely unused, obsolete, redundant, or no longer relevant to the application.

This includes:

- Unused source files, modules, functions, classes, and methods.
- Dead code and unreachable code.
- Redundant scripts and duplicate implementations.
- Unused dependencies and packages.
- Obsolete configuration files and settings.
- Unused assets and resources.
- Outdated temporary files and unnecessary development artifacts.
- Abandoned code from previous implementations.
- Unnecessary generated files and obsolete build artifacts.

### Cleanup Safeguards

1. Verify that each item is genuinely unused before removing it.
2. Check dynamic imports, runtime references, configuration-based loading, plugins, and external dependencies before declaring something unused.
3. Never remove files simply because they are not directly imported or referenced.
4. Preserve essential project files, Git history, documentation, licenses, and required runtime resources.
5. Never delete original product images, user data, or valuable processing outputs.
6. Remove unused dependencies from the appropriate dependency management files.
7. Update all references after removing or relocating files.
8. Ensure that cleanup does not break existing functionality.

Do not keep obsolete files just because they already exist in the project.

The final project should contain only the files, dependencies, modules, and resources required for the application, its maintenance, testing, and documentation.

**The objective is a genuinely clean codebase, not just a reorganized one.**

---

## 7. Phase Six: Refactor and Implement

After the architecture and workflow have been defined:

1. Refactor the application into logical, reusable modules.
2. Separate presentation logic from processing logic.
3. Move shared functionality into appropriate utility modules.
4. Remove obsolete code only after verifying that it is genuinely unused.
5. Improve error handling and exception management.
6. Add meaningful logging instead of relying on scattered print statements.
7. Make configuration management consistent.
8. Ensure imports and dependencies are clean.
9. Improve type hints and documentation where useful.
10. Preserve existing features and processing behavior.

Do not rewrite working components unnecessarily.

Prefer incremental refactoring over a complete rewrite.

Avoid excessive abstraction, unnecessary design patterns, and overengineering.

---

## 8. Phase Seven: User Experience Improvements

Make the application intuitive and user-friendly.

Review the entire user interaction workflow and improve it where necessary.

Focus on:

- Clear and consistent interface labels.
- Logical organization of controls.
- Easy-to-understand processing stages.
- Clear input and output directory information.
- Visible processing progress.
- Meaningful success and error messages.
- Useful summaries after processing.
- Easy access to processed and final images.
- Prevention of accidental operations.
- Sensible default settings.

A user should be able to understand where to place images, how to start processing, where to find the results, and what to do next without reading technical documentation.

Do not introduce unnecessary UI complexity.

Maintain a consistent visual language and interaction pattern throughout the application.

---

## 9. Phase Eight: Testing and Validation

After implementation, thoroughly test the application.

At minimum:

- Verify that the application starts correctly.
- Test the complete image processing workflow.
- Verify all input and output paths.
- Test directory creation and file handling.
- Verify that original images remain unchanged.
- Test duplicate filenames.
- Test missing or invalid input files.
- Test error handling.
- Verify that all existing features still work.
- Check for broken imports and missing dependencies.
- Run relevant automated tests.
- Check that the new directory structure works on the target operating system.

Compare the new application against the original behavior.

Pay particular attention to image quality, image dimensions, output formats, file naming, and processing results.

Do not silently change existing image processing algorithms or quality settings.

Do not claim that a feature works unless you have actually tested it.

Fix all issues introduced by the refactoring.

---

## 10. Phase Nine: Documentation

Update or create the following documentation:

### README.md
- Application overview.
- Installation instructions.
- Dependencies.
- Setup and configuration.
- How to run the application.
- Basic usage instructions.

### ARCHITECTURE.md
- New application architecture.
- Module responsibilities.
- Component relationships.
- Design decisions.

### WORKFLOW.md
- Complete image processing workflow.
- Input and output directories.
- Processing stages.
- File management rules.

### CHANGELOG.md
- Summary of architectural changes.
- Removed and added components.
- Improvements and bug fixes.
- Important behavior changes, if any.

Documentation must reflect the actual implementation, not an assumed or planned architecture.

---

## 11. Phase Ten: Final Git Commit and Verification

After all implementation and testing are complete:

1. Review the complete Git diff.
2. Ensure no original user data, credentials, API keys, or sensitive configuration files have been accidentally committed.
3. Verify that `.gitignore` appropriately excludes temporary files, caches, local environments, and sensitive data.
4. Confirm that no required project files have been excluded.
5. Remove only verified obsolete development artifacts.
6. Run the final application tests.
7. Commit the refactored application with a descriptive commit message.
8. Keep the original backup branch/tag intact.

Never force-push or overwrite the original recovery point.

---

## 12. Critical Rules

These rules are mandatory throughout the entire project:

- Understand first, modify second.
- Back up the project in Git before any modification.
- Never delete original images or user data.
- Never silently change image processing algorithms or output quality.
- Preserve all existing functionality unless a change is explicitly justified.
- Remove genuinely unused code and resources.
- Do not retain obsolete files merely for convenience.
- Do not introduce unnecessary dependencies.
- Do not create excessive abstraction or overengineer the project.
- Do not leave broken imports, obsolete paths, or partially migrated components.
- Do not hide errors or report untested features as successful.
- Keep the application compatible with its existing target environment.
- Make architectural decisions based on the actual codebase, not assumptions.
- Verify every major migration and cleanup operation.
- Keep all changes traceable through Git.

If you encounter uncertainty about whether a component or file is safe to remove, investigate further instead of guessing.

---

## 13. Final Deliverables

When finished, provide a comprehensive report containing:

1. Summary of the original application's problems.
2. Overview of the new architecture.
3. Old vs. new directory structure.
4. List of renamed, moved, created, and removed files.
5. List of removed unused dependencies and resources.
6. Description of the improved image processing workflow.
7. User interface improvements.
8. Testing performed and actual results.
9. Known limitations or remaining issues.
10. Git backup branch/tag name.
11. Final refactoring commit hash.
12. Instructions for running and using the reorganized application.

Also provide a clear explanation of how to restore the original version if necessary.

---

## 14. Final Objective

Transform the existing application into a professionally structured, modular, clean, maintainable, reliable, and user-friendly product image processing tool.

The final result must have:

- A well-designed modular architecture.
- A logical and intuitive directory structure.
- A clean and optimized codebase.
- No genuinely unused code or unnecessary project resources.
- A clearly defined image processing workflow.
- A user-friendly interface.
- Reliable error handling and logging.
- Verified preservation of existing functionality.
- Complete and accurate documentation.
- A verified Git recovery point.

**Take ownership of the architectural decisions, but make every change carefully, incrementally, and verifiably. The priority is not simply to make the project look organized; it is to make it genuinely professional, clean, and maintainable.**
