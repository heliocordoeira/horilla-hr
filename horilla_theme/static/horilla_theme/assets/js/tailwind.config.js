// Turi branding override (hub turi / Turi.RH) -- ver docs/TURI_BRANDING.md
// Paleta extraida dos arquivos oficiais de marca fornecidos pela Turi.
// Roxo Imperial (#4B2D83) assume o papel estrutural que o Horilla original
// dava ao "primary" (laranja-avermelhado) -- institucional, predominante.
// Laranja Pulso (#FF7A01) fica disponivel como "accent" para destaques
// pontuais (CTAs, indicadores), sem dominar a interface.
window.tailwind.config = {
  theme: {
    colors: {
      white: '#FFFFFF',
      primary: {
        50: '#F7F5FA',
        100: '#F3F0F9',
        200: '#E7E2F1',
        300: '#D4CBE8',
        400: '#B3A3D1',
        500: '#9B8FBE',
        600: '#4B2D83',
        700: '#3F2570',
        800: '#321D59',
        900: '#1F1630',
      },

      dark: {
        50: '#E6E6E6',
        100: '#A8A8A8',
        200: '#515151',
        300: '#321D59',
        400: '#64748B',
        500: '#1F1630',
        600: '#000000',
      },

      secondary: {
        50: '#f8fafc',
        100: '#f1f5f9',
        200: '#e2e8f0',
        300: '#cbd5e1',
        400: '#D4CBE8',
        500: '#9B8FBE',
        600: '#4B2D83',
        700: '#334155',
        800: '#1e293b',
        900: '#0f172a',
      },
      success: {
        light: "#86efac",
        DEFAULT: "#22c55e",
        dark: "#15803d",
      },
      warning: {
        light: "#fde68a",
        DEFAULT: "#f59e0b",
        dark: "#b45309",
      },
      danger: {
        light: "#fca5a5",
        DEFAULT: "#ef4444",
        dark: "#b91c1c",
      },

      brand: {
        200: '#E7E2F1',
        300: '#D4CBE8',
        500: '#9B8FBE',
        600: '#4B2D83',
        700: '#3F2570',
        800: '#321D59',
      },

      accent: {
        400: '#FEAE5C',
        500: '#FF7A01',
        600: '#E66E01',
      },

      color: {
        600: '#374151',
      },
    },
    extend: {
      boxShadow: {
        card: "0px 0px 10px rgba(0, 0, 0, 0.05)",
      },
      spacing: {
        18: "4.5rem",
        72: "18rem",
        84: "21rem",
        96: "24rem",
      },
      borderRadius: {
        "4xl": "2rem",
        "5xl": "2.5rem",
      },
      fontSize: {
        xxs: "0.625rem",
      },
      height: {
        "screen-50": "50vh",
        "screen-75": "75vh",
      },
    },
  },
};
