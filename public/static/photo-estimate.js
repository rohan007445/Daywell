(() => {
  const form = document.getElementById('photo-analysis-form');
  if (!form) return;
  const photoInput = document.getElementById('food-photo');
  const consent = form.querySelector('[name="consent"]');
  const analyzeButton = document.getElementById('analyze-photo');
  const preview = document.getElementById('photo-preview');
  const status = document.getElementById('photo-status');
  const results = document.getElementById('photo-results');
  const itemsHost = document.getElementById('photo-items');
  const totalOutput = document.getElementById('photo-total-calories');
  const saveForm = document.getElementById('photo-save-form');
  const jsonField = document.getElementById('photo-foods-json');
  let items = [];
  let previewUrl = null;

  function syncButton() {
    analyzeButton.disabled = !(photoInput.files.length && consent.checked) || form.dataset.loading === 'true';
  }

  photoInput.addEventListener('change', () => {
    status.textContent = '';
    results.hidden = true;
    items = [];
    const file = photoInput.files[0];
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    preview.hidden = !file;
    if (file) {
      if (file.size > 8 * 1024 * 1024) {
        status.textContent = 'Choose an image under 8 MB.';
        photoInput.value = '';
        preview.hidden = true;
      } else {
        previewUrl = URL.createObjectURL(file);
        preview.src = previewUrl;
      }
    }
    syncButton();
  });
  consent.addEventListener('change', syncButton);

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!photoInput.files.length || !consent.checked) return;
    form.dataset.loading = 'true';
    syncButton();
    results.hidden = true;
    status.textContent = 'Looking at the visible foods and estimating portions…';
    try {
      const response = await fetch(form.action, { method: 'POST', body: new FormData(form) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not analyze that photo.');
      items = data.items || [];
      if (!items.length) {
        status.textContent = data.notes || 'No clear food was detected. Try a closer, well-lit photo.';
        return;
      }
      document.getElementById('photo-confidence').textContent = `${data.confidence || 'low'} confidence`;
      document.getElementById('photo-notes').textContent = data.notes || 'Portions and ingredients are estimated from the image.';
      renderItems();
      results.hidden = false;
      status.textContent = 'Estimate ready. Review and adjust the items before saving.';
    } catch (error) {
      status.textContent = error.message || 'Could not analyze that photo. Try again.';
    } finally {
      form.dataset.loading = 'false';
      syncButton();
    }
  });

  function field(labelText, key, value, numeric = false) {
    const label = document.createElement('label');
    label.className = numeric ? 'estimate-field compact' : 'estimate-field';
    label.append(document.createTextNode(labelText));
    const input = document.createElement('input');
    input.dataset.key = key;
    if (numeric) {
      input.type = 'number';
      input.min = '0';
      input.max = key === 'calories' ? '5000' : '500';
      input.step = key === 'calories' ? '1' : '0.1';
      input.value = Number(value || 0);
      input.required = true;
    } else {
      input.type = 'text';
      input.maxLength = 100;
      input.value = value || '';
      input.required = true;
    }
    label.append(input);
    return label;
  }

  function renderItems() {
    itemsHost.replaceChildren();
    items.forEach((item, index) => {
      const card = document.createElement('div');
      card.className = 'estimate-item';
      const heading = document.createElement('div');
      heading.className = 'estimate-item-heading';
      const title = document.createElement('b');
      title.textContent = `Food ${index + 1}`;
      const range = document.createElement('small');
      range.textContent = `${item.calories_low}–${item.calories_high} kcal estimated range · about ${item.estimated_grams} g`;
      heading.append(title, range);
      const fields = document.createElement('div');
      fields.className = 'estimate-fields';
      fields.append(
        field('Food', 'food_name', item.food_name),
        field('Portion', 'portion', item.portion),
        field('Calories', 'calories', item.calories, true),
        field('Protein (g)', 'protein_g', item.protein_g, true),
        field('Carbs (g)', 'carbs_g', item.carbs_g, true),
        field('Fat (g)', 'fat_g', item.fat_g, true)
      );
      card.append(heading, fields);
      itemsHost.append(card);
    });
    itemsHost.querySelectorAll('input').forEach((input) => input.addEventListener('input', updateTotal));
    updateTotal();
  }

  function currentItems() {
    return [...itemsHost.querySelectorAll('.estimate-item')].map((card) => {
      const result = {};
      card.querySelectorAll('input[data-key]').forEach((input) => {
        result[input.dataset.key] = input.type === 'number' ? Number(input.value) : input.value.trim();
      });
      return result;
    });
  }

  function updateTotal() {
    const current = currentItems();
    totalOutput.textContent = current.reduce((sum, item) => sum + (Number(item.calories) || 0), 0);
  }

  saveForm.addEventListener('submit', (event) => {
    const current = currentItems();
    if (!current.length || current.some((item) => !item.food_name || !item.portion || !Number.isFinite(item.calories) || item.calories < 0)) {
      event.preventDefault();
      status.textContent = 'Check that every food has a name, portion, and calorie value.';
      return;
    }
    jsonField.value = JSON.stringify(current);
  });
})();
