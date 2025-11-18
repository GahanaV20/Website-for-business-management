new Chart(document.getElementById('projectPieChart'), {
    type: 'pie',
    data: data,
    options: {
        responsive: false,
        maintainAspectRatio: false,
        plugins: {
            legend: {
                position: 'bottom',
            },
        }
    }
});

