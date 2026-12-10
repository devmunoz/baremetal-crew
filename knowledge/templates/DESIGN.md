---
version: alpha
name: Brand Name / Theme Name
description: Visual identity and design tokens (Optional — use only for projects with a UI).
colors:
  primary: "#1A1C1E"
  secondary: "#6C7278"
  tertiary: "#B8422E"
  background: "#FFFFFF"
  surface: "#F8F9FA"
typography:
  h1:
    fontFamily: Public Sans, sans-serif
    fontSize: 48px
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: -0.02em
  body:
    fontFamily: Public Sans, sans-serif
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: 4px
  md: 8px
  lg: 16px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
components:
  button:
    background: "{colors.primary}"
    color: "{colors.background}"
    borderRadius: "{rounded.md}"
---

# DESIGN.md (Optional — UI Projects Only)

## Overview
Visual personality, target audience, and intended feel.

## Colors & Typography
Color roles, contrast rules, font hierarchy, and readable line heights.

## Layout, Elevation & Shapes
Spacing scale, grid/margins, shadows/overlays, and border-radius conventions.

## Components & Do's/Don'ts
Token mappings for reusable components, concrete visual anti-patterns to avoid, and E2E testability hooks (`data-testid` in `kebab-case` + semantic ARIA roles/labels on interactive elements).
